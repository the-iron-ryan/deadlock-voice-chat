"""Train heroes and get them talking, unattended, one after another.

    uv run dlv-add-hero <codename> [<codename> ...] [--gpt-only | --check-only] [--background]
    uv run dlv-add-hero --stop          end a run that was started with --background

For each hero:

    1. dlv-train                     (retried once with a smaller batch if it fails;
                                      only the half that failed is redone)
    2. dlv-eval --audition --apply   (tries reference clips, saves the best)
    3. dlv-eval --name auto          (pauses, intensity, similarity, word errors)

The audition picks its candidates by measurement alone. To have it also try
clips chosen for the character (a line that sounds like who the hero is), list
their ids in data/dataset/<codename>/also.txt before step 2 starts, one per
line; `a+b` tries two clips joined. The file can be written while step 1 runs:
the measurements it needs (labels.json) are there after a few minutes.

Each step logs to data/logs/<step>_<hero>.log, data/logs/status.txt gets a line
when each starts and ends, and data/logs/done_<hero> appears at the end of a
hero. The machine is kept awake meanwhile. `--background` carries on after the
terminal is closed, which is how the installer starts it for someone who chose
to train the voices instead of downloading them (install.py); `--stop` ends
such a run. A hero still has to be added to config/heroes.yaml to show up in the chat
page.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

import psutil

from . import config
from .dataset import dataset_dir
from .paths import LOGS_DIR, MODELS_DIR, PROJECT_ROOT
from .system import background, command_lines, file_name, stay_awake, stop_tree

RETRY_BATCH_SIZE: int = config.load("release")["training"]["retry_batch_size"]

STATUS: Path = LOGS_DIR / "status.txt"  # a line when each step starts and ends: how a run is followed
TRAIN_MODULE: str = "deadlock_voice.gsv"
EVAL_MODULE: str = "deadlock_voice.evaluate"
PROGRAM_NAMES: set[str] = {"dlv-add-hero", "deadlock_voice.add_hero"}  # what a run of this program is started as
started: list[subprocess.Popen[bytes]] = []


def note(text: str) -> None:
    """Print a dated line and add it to status.txt."""
    line = f"{time.strftime('%m-%d %H:%M')} {text}"
    print(line, flush=True)
    with STATUS.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def step(name: str, module: str, *args: str) -> bool:
    """Run one module of the project to its end, logging to <name>.log; whether it succeeded."""
    note(f"start {name}")
    with (LOGS_DIR / f"{name}.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen([sys.executable, "-u", "-m", module, *args], cwd=PROJECT_ROOT,
                                   stdout=log, stderr=subprocess.STDOUT)
        try:
            code = process.wait()
        except BaseException:
            stop_tree(process)
            raise
    note(f"end   {name} exit={code}")
    return code == 0


def also(hero: str) -> str:
    """The clip ids in the hero's also.txt, joined by commas ("" if there is none)."""
    path = dataset_dir(hero) / "also.txt"
    if not path.is_file():
        return ""
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    return ",".join(re.findall(r"[^\s,]+", "\n".join(lines)))


def add(hero: str, gpt_only: bool = False, check_only: bool = False) -> None:
    """Train one hero, pick its reference clips and measure it, leaving done_<hero> at the end."""
    done = LOGS_DIR / f"done_{hero}"
    done.unlink(missing_ok=True)
    retry_batch = str(RETRY_BATCH_SIZE)
    sovits = MODELS_DIR / hero / "sovits.pth"
    if gpt_only:
        step(f"gpt_{hero}", TRAIN_MODULE, "--hero", hero, "--gpt-only")
    elif not check_only:
        before = sovits.stat().st_mtime_ns if sovits.is_file() else None
        if not step(f"train_{hero}", TRAIN_MODULE, "--hero", hero):
            if sovits.is_file() and sovits.stat().st_mtime_ns != before:
                # The long half finished; only the prosody half is missing.
                step(f"gpt_{hero}", TRAIN_MODULE, "--hero", hero, "--gpt-only", "--gpt-batch-size", retry_batch)
            else:
                step(f"train_{hero}_retry", TRAIN_MODULE, "--hero", hero, "--batch-size", retry_batch)
    if sovits.is_file() and (MODELS_DIR / hero / "gpt.ckpt").is_file():
        extra = also(hero)
        step(f"audition_{hero}", EVAL_MODULE, "--hero", hero, "--audition", "--apply",
             *(["--also", extra] if extra else []))
        step(f"eval_{hero}", EVAL_MODULE, "--hero", hero, "--name", "auto")
    else:
        note(f"SKIP  {hero}: no trained weights")
    done.touch()


def start(heroes: list[str], *options: str) -> int:
    """Begin a run that carries on by itself, after the terminal or the installer is closed.

    Parameters
    ----------
    heroes : list[str]
        The codenames to train, in order.
    *options : str
        `--gpt-only` or `--check-only`, passed on to the run.

    Returns
    -------
    int
        The run's process id.
    """
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    with (LOGS_DIR / "add_hero.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen([sys.executable, "-u", "-m", "deadlock_voice.add_hero", *options, *heroes],
                                   cwd=PROJECT_ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                   **background())
    started.append(process)  # kept, so that Python does not complain of a program it no longer watches
    return process.pid


def runs() -> list[psutil.Process]:
    """The runs of this program that are going on, other than the one that asks."""
    me = psutil.Process()
    mine = {me.pid, *(parent.pid for parent in me.parents())}  # `uv run dlv-add-hero --stop` is one too
    return [process for process, command in command_lines()
            if process.pid not in mine
            and any(file_name(word).removesuffix(".exe") in PROGRAM_NAMES for word in command[:5])]


def stop() -> int:
    """End every run and the training it is in the middle of, and return how many there were."""
    found = runs()
    outer = [run for run in found if not any(parent in found for parent in run.parents())]
    for run in outer:
        stop_tree(run, grace=5.0)
    if outer:
        note("STOP  ended by --stop; the hero it was on is left half done and is trained again next time")
    return len(outer)


def main() -> None:
    """Run `dlv-add-hero`."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("heroes", nargs="*", metavar="codename")
    only = parser.add_mutually_exclusive_group()
    only.add_argument("--gpt-only", action="store_true", help="retrain just the prosody half of trained heroes")
    only.add_argument("--check-only", action="store_true", help="skip training: audition and measure only")
    parser.add_argument("--background", action="store_true", help="carry on after the terminal is closed")
    parser.add_argument("--stop", action="store_true", help="end a run that was started with --background")
    args = parser.parse_args()
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    if args.stop:
        ended = stop()
        print(f"Stopped {ended} run{'s' if ended != 1 else ''}." if ended else "Nothing was running.")
        return
    if not args.heroes:
        parser.error("name at least one hero by codename")
    if args.background:
        options = [word for word in ("--gpt-only", "--check-only") if getattr(args, word[2:].replace("-", "_"))]
        print(f"Started (process {start(args.heroes, *options)}); progress in {STATUS}")
        return
    with stay_awake("training voices") as awake:
        if not awake:
            print("Could not keep the machine from sleeping: make sure it does not go to sleep by itself.")
        for hero in args.heroes:
            add(hero, args.gpt_only, args.check_only)


if __name__ == "__main__":
    main()

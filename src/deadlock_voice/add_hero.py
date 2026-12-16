"""Train heroes and get them talking, unattended, one after another.

    uv run dlv-add-hero <codename> [<codename> ...] [--gpt-only | --check-only] [--background]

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
terminal is closed. A hero still has to be added to heroes.py to show up in the
chat page.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time

from .dataset import dataset_dir
from .paths import DATA_DIR, MODELS_DIR, PROJECT_ROOT
from .system import background, stay_awake, stop_tree

_LOGS = DATA_DIR / "logs"
_TRAIN, _EVAL = "deadlock_voice.gsv", "deadlock_voice.evaluate"


def _note(text: str) -> None:
    line = f"{time.strftime('%m-%d %H:%M')} {text}"
    print(line, flush=True)
    with (_LOGS / "status.txt").open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def _step(name: str, module: str, *args: str) -> bool:
    _note(f"start {name}")
    with (_LOGS / f"{name}.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen([sys.executable, "-u", "-m", module, *args], cwd=PROJECT_ROOT,
                                   stdout=log, stderr=subprocess.STDOUT)
        try:
            code = process.wait()
        except BaseException:
            stop_tree(process)
            raise
    _note(f"end   {name} exit={code}")
    return code == 0


def also(hero: str) -> str:
    """The clip ids in the hero's also.txt, joined by commas ("" if there is none)."""
    path = dataset_dir(hero) / "also.txt"
    if not path.is_file():
        return ""
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    return ",".join(re.findall(r"[^\s,]+", "\n".join(lines)))


def add(hero: str, gpt_only: bool = False, check_only: bool = False) -> None:
    (_LOGS / f"done_{hero}").unlink(missing_ok=True)
    sovits = MODELS_DIR / hero / "sovits.pth"
    if gpt_only:
        _step(f"gpt_{hero}", _TRAIN, "--hero", hero, "--gpt-only")
    elif not check_only:
        before = sovits.stat().st_mtime_ns if sovits.is_file() else None
        if not _step(f"train_{hero}", _TRAIN, "--hero", hero):
            if sovits.is_file() and sovits.stat().st_mtime_ns != before:
                # The long half finished; only the prosody half is missing.
                _step(f"gpt_{hero}", _TRAIN, "--hero", hero, "--gpt-only", "--gpt-batch-size", "6")
            else:
                _step(f"train_{hero}_retry", _TRAIN, "--hero", hero, "--batch-size", "6")
    if sovits.is_file() and (MODELS_DIR / hero / "gpt.ckpt").is_file():
        extra = also(hero)
        _step(f"audition_{hero}", _EVAL, "--hero", hero, "--audition", "--apply", *(["--also", extra] if extra else []))
        _step(f"eval_{hero}", _EVAL, "--hero", hero, "--name", "auto")
    else:
        _note(f"SKIP  {hero}: no trained weights")
    (_LOGS / f"done_{hero}").touch()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("heroes", nargs="+", metavar="codename")
    only = parser.add_mutually_exclusive_group()
    only.add_argument("--gpt-only", action="store_true", help="retrain just the prosody half of trained heroes")
    only.add_argument("--check-only", action="store_true", help="skip training: audition and measure only")
    parser.add_argument("--background", action="store_true", help="carry on after the terminal is closed")
    args = parser.parse_args()
    _LOGS.mkdir(parents=True, exist_ok=True)
    if args.background:
        rest = [word for word in sys.argv[1:] if word != "--background"]
        with (_LOGS / "add_hero.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen([sys.executable, "-u", "-m", "deadlock_voice.add_hero", *rest], cwd=PROJECT_ROOT,
                                       stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, **background())
        print(f"Started (process {process.pid}); progress in {_LOGS / 'status.txt'}")
        return
    with stay_awake("training voices") as awake:
        if not awake:
            print("Could not keep the machine from sleeping: make sure it does not go to sleep by itself.")
        for hero in args.heroes:
            add(hero, args.gpt_only, args.check_only)


if __name__ == "__main__":
    main()

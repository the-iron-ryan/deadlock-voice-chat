"""Put the mod into the game, or bring an installed one up to date, on Linux and Windows.

    ./install.sh, or install.bat on Windows      the same, and fetches uv if it is missing
    uv run dlv-install [--hero CODENAME ...] [--voices N] [--game-hero CODENAME]
                       [--volume N] [--gpu nvidia|amd|cpu] [--no-autostart]
                       [--no-addon] [--train [--start-training] | --download]
                       [--gui | --plain | --yes | --update]

In a terminal it opens a wizard (tui.py), and with `--gui` the same pages in a
window (gui.py). `--plain` and `--yes` print the steps as plain text, which is
also what the wizard and the window run underneath (wizard.py), so there is
one installer.

Run it once to install, and again after anything changes: a Deadlock update,
new code, new voices, an edit to the heroes. It skips what is done already and
remembers the options from last time. `--update` (scripts/update.sh) is that
second run with nothing asked.

    1. the speech engine               dlv-setup
    2. the voices                      dlv-download, if any are missing; with --train
                                       none, and the missing ones are left to train
    3. each hero's lines               dlv-extract, from your own copy of the game
    4. the add-on                      dlv-addon build + install (only with the game closed)
    5. starting with the game          dlv-autostart install, which also restarts the
                                       watcher: how new code and voices get used
    6. a report of what is installed
    7. with --train: the training      dlv-add-hero --background, if it is asked for:
                                       about 45 minutes a voice, on a large graphics card

To take it out of the game again: uv run dlv-autostart remove, then uv run dlv-addon remove
"""

from __future__ import annotations

import argparse
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TypedDict

from . import add_hero, addon, autostart, config, engine, weights
from .dataset import dataset_dir
from .extract import extract, write_game_terms
from .files import read_json, write_json
from .gpu import VOICE_TIERS, recommended_voices  # noqa: F401  (the wizard and the tests ask for them here)
from .gsv import GSV_PYTHON, VOICE_BYTES, GsvServer
from .heroes import HEROES
from .paths import MODELS_DIR, PROJECT_ROOT, TOOLS_DIR, find_game_dir
from .system import WINDOWS, ensure_ffmpeg

SETTINGS: dict[str, Any] = config.load("installer")

# What the plain installer prints and the wizard follows it by (wizard.Progress): each step's
# title after "== ", the title of the closing report, and the start of the line that says how
# to train from a terminal, which the wizard keeps off its last page.
STEPS: tuple[str, ...] = ("Speech engine", "Voices", "Heroes' lines from the game", "Add-on", "Starting with the game")
REPORT: str = "What is installed"
TRAIN_HINT: str = "To train them:"

CHOICES_FILE: Path = addon.ADDON_DIR / "install.json"

TRAIN_MINUTES: int = SETTINGS["training"]["minutes_per_voice"]
TRAIN_CARD_GIB: int = SETTINGS["training"]["card_gib"]
TRAIN_CARD: int = TRAIN_CARD_GIB * 2**30
FIRST_VOICE_BYTES: int = int(SETTINGS["video_memory"]["first_voice_gib"] * 2**30)
MIN_COLUMNS: int = SETTINGS["terminal"]["min_columns"]
MIN_LINES: int = SETTINGS["terminal"]["min_lines"]


class SavedChoices(TypedDict):
    """What was chosen last time, as install.json holds it."""

    heroes: list[str] | None  # None: all of them, which includes heroes that a later version adds
    addon: bool
    autostart: bool
    train: bool  # True: the voices are trained here and not downloaded


def plural(count: int, noun: str) -> str:
    """Give a count with its noun, such as "1 voice" or "3 voices"."""
    return f"{count} {noun}{'s' if count != 1 else ''}"


def voices_memory(voices: int) -> int:
    """Give the bytes of video memory the voices take while speaking, with this many kept loaded."""
    return FIRST_VOICE_BYTES + (voices - 1) * VOICE_BYTES


def training_time(voices: int) -> str:
    """Say how long training this many voices takes, as people say it."""
    if voices <= 1:
        return f"about {TRAIN_MINUTES} minutes"
    return f"about {max(2, round(voices * TRAIN_MINUTES / 60))} hours"


def saved_choices() -> SavedChoices:
    """Read what was chosen last time.

    Where nothing was, or the file cannot be read, that is all heroes,
    downloaded, with the add-on and the autostart. Heroes that are gone from
    the mod since are left out.
    """
    try:
        saved = read_json(CHOICES_FILE, {}, strict=False)
    except OSError:
        saved = {}
    saved = saved if isinstance(saved, dict) else {}
    heroes = saved.get("heroes")
    return {"heroes": [hero for hero in heroes if hero in HEROES] if isinstance(heroes, list) else None,
            "addon": saved.get("addon") is not False, "autostart": saved.get("autostart") is not False,
            "train": saved.get("train") is True}


def remember(heroes: list[str] | None, with_addon: bool = True, with_autostart: bool = True,
             train: bool = False) -> None:
    """Write down what was chosen, for the wizard to start from and `--update` to go by."""
    write_json(CHOICES_FILE, {"heroes": heroes, "addon": with_addon, "autostart": with_autostart, "train": train})


def chosen_heroes(asked: list[str] | None) -> list[str] | None:
    """Give the heroes to fetch voices for: as asked with --hero, else as last time; None is all of them."""
    if not asked:
        return saved_choices()["heroes"]
    return None if "all" in asked else [hero for hero in HEROES if hero in asked]


def wanted_voices(chosen: list[str] | None, voiced: list[str], behind: list[str]) -> list[str]:
    """Give what to download: the chosen heroes without a voice, and those whose download is an older release."""
    chosen = list(HEROES) if chosen is None else chosen
    return [hero for hero in chosen if hero not in voiced] + [hero for hero in behind if hero in chosen]


def left_to_train(chosen: list[str] | None, voiced: list[str]) -> list[str]:
    """Give the chosen heroes without a voice, where the voices are trained here.

    A voice that is here already, downloaded or trained, is never trained over.
    """
    return [hero for hero in (HEROES if chosen is None else chosen) if hero not in voiced]


def was_installed() -> bool:
    """Tell whether this copy has been installed before, even in part."""
    return addon.is_installed() or autostart.is_set_up() or GSV_PYTHON.is_file()


def at_terminal() -> bool:
    """Tell whether someone is there to answer a question."""
    return bool(sys.stdin and sys.stdin.isatty())


def agreed(question: str, yes: bool) -> bool:
    """Ask a yes-or-no question, unless `yes` has answered it; without a terminal the answer is no."""
    if yes:
        return True
    if not at_terminal():
        print(f"{question} Not without a yes: run this in a terminal, or pass --yes.")
        return False
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


def voiced_heroes() -> list[str]:
    """Give the heroes whose voice is here, downloaded or trained."""
    return [hero for hero in HEROES if GsvServer.weights(hero)[2]]


def announce_step(title: str) -> None:
    """Print a step's title the way the wizard looks for it."""
    print(f"\n== {title}", flush=True)


def get_voices(yes: bool, chosen: list[str] | None = None) -> None:
    """Download the chosen heroes' voices that are missing or from an older release.

    Voices trained here are left alone, and so is every voice that is here
    already and was not chosen: nothing is ever deleted.
    """
    voiced = voiced_heroes()
    wanted = wanted_voices(chosen, voiced, weights.behind(voiced))
    if not wanted:
        print("up to date")
        return
    of = len(HEROES) if chosen is None else len(chosen)
    size = f"about {len(wanted) * weights.VOICE_DOWNLOAD / 1e9:.1f} GB"
    if agreed(f"{len(wanted)} of {of} voices are missing or out of date ({size}). Download them?", yes):
        weights.download(wanted)
    else:
        print("Left as they are; `uv run dlv-download` gets them later.")


def to_be_trained(chosen: list[str] | None) -> list[str]:
    """Run the voices step where they are trained here: download nothing, and say what is left to train."""
    wanted = left_to_train(chosen, voiced_heroes())
    if not wanted:
        print("up to date: every chosen hero has a voice, so there is nothing to train")
        return wanted
    print("Nothing is downloaded: the voices are trained on this PC (--train).")
    print(f"To train: {plural(len(wanted), 'voice')}, {training_time(len(wanted))} "
          f"({', '.join(HEROES[hero]['name'] for hero in wanted)})")
    return wanted


def get_lines(game_dir: Path, also: Sequence[str] = ()) -> None:
    """Extract the lines of every hero who has a voice and no lines yet.

    Parameters
    ----------
    game_dir : Path
        The game's `citadel` folder.
    also : Sequence[str]
        Heroes still to be trained, whose lines are what a voice is trained from.
    """
    voiced = voiced_heroes()
    wanted = [hero for hero in HEROES if (hero in also or hero in voiced)
              and not (dataset_dir(hero) / "manifest.jsonl").is_file()]
    if not wanted:
        print("up to date")
        return
    for number, hero in enumerate(wanted, 1):
        print(f"[{number}/{len(wanted)}] {HEROES[hero]['name']}", flush=True)
        extract(hero, game_dir)
    write_game_terms(game_dir)


def put_in_game(game_dir: Path, yes: bool) -> None:
    """Build the add-on and put it into the game's folder, asking first the first time."""
    if addon.game_is_running():
        print("Deadlock is running, and it reads the add-on only when it starts: left as it is.\n"
              "Close the game and run this again if the game or the add-on has changed.")
        return
    addon.build(game_dir)
    if not addon.is_installed():  # agreed to once already if it is: this is the update
        print(addon.WARNING)
        if not agreed("\nInstall the add-on?", yes):
            print("The add-on was not installed, so the game's chat is not spoken.")
            return
    addon.install(game_dir)


def uv_command() -> str:
    """Give `uv` as it is typed in the mod's folder.

    That is its name, or the path of the Windows installer's own copy where
    there is no other.
    """
    own = TOOLS_DIR / "uv" / ("uv.exe" if WINDOWS else "uv")
    return "uv" if shutil.which("uv") or not own.is_file() else str(own.relative_to(PROJECT_ROOT))


def training_blocked() -> str:
    """Say why the training cannot be started just now; "" if it can."""
    if add_hero.runs() or autostart.training_is_running():
        return ("A voice is already being trained or measured on this PC, and the graphics card takes one such "
                f"job at a time. Its progress is in {add_hero.STATUS}.")
    if addon.game_is_running():
        return ("Deadlock is running, and the game with its voices leaves the graphics card no room to train. "
                "Close the game and start the training then.")
    if not GSV_PYTHON.is_file():
        return "The speech engine is not installed, and it is what trains: run the installer to its end first."
    return ""


def start_training(heroes: list[str]) -> tuple[bool, str]:
    """Start training these heroes' voices, one after another, as a job that carries on by itself.

    Returns
    -------
    tuple[bool, str]
        Whether it began, and what to tell the person either way.
    """
    if not heroes:
        return False, "Every chosen hero has a voice: there is nothing to train."
    if reason := training_blocked():
        return False, reason
    add_hero.start(heroes)
    return True, (f"Training {plural(len(heroes), 'voice')} has started, {training_time(len(heroes))} in all. "
                  "It carries on by itself: leave the PC on, and Deadlock closed, until it is done.\n"
                  f"Progress: {add_hero.STATUS}\n"
                  f"To stop it: restart the PC, or run  {uv_command()} run dlv-add-hero --stop  in {PROJECT_ROOT}\n"
                  "While it trains, the game's chat is not spoken. When it is done, the trained heroes are "
                  "spoken the next time you play.")


def report(game_dir: Path, chosen: list[str] | None = None, train: bool = False) -> None:
    """Print what is installed: the add-on, the autostart, and which heroes have a voice."""
    addon.status(game_dir)
    autostart.status()
    voiced = voiced_heroes()
    without = [hero for hero in HEROES if hero not in voiced]
    left_out = [HEROES[hero]["name"] for hero in without if chosen is not None and hero not in chosen]
    missing = [HEROES[hero]["name"] for hero in without if chosen is None or hero in chosen]
    unlisted = sorted(folder.name for folder in MODELS_DIR.glob("*")
                      if folder.name not in HEROES and not folder.name.startswith("ratking-")
                      and GsvServer.weights(folder.name)[2])
    print(f"Voices: {len(voiced)} ({', '.join(HEROES[hero]['name'] for hero in voiced)})")
    if left_out:
        print(f"Not chosen, so not spoken: {', '.join(left_out)}  (run the installer again to add them)")
    if missing and train:
        print(f"Not trained yet, so not spoken: {', '.join(missing)}")
    elif missing:
        print(f"No voice yet, so not spoken: {', '.join(missing)}  (uv run dlv-download, or train them)")
    if unlisted:
        print(f"Trained but not set up in config/heroes.yaml, so not used: {', '.join(unlisted)}")


def open_wizard(args: argparse.Namespace) -> int | None:
    """Open the window or the terminal wizard, if one was asked for or suits where this runs.

    Returns
    -------
    int | None
        How it ended, or None where the plain steps are to run instead.
    """
    if args.gui:
        from . import gui
        return gui.run(args)
    if args.yes or args.plain or not (at_terminal() and sys.stdout.isatty()):
        return None
    width, height = shutil.get_terminal_size()
    if width < MIN_COLUMNS or height < MIN_LINES:
        print(f"This terminal is {width} by {height} characters, too small for the wizard "
              f"({MIN_COLUMNS} by {MIN_LINES}): carrying on in plain text.\n")
        return None
    from . import tui
    return tui.run(args)


def arguments_parser() -> argparse.ArgumentParser:
    """Build the parser for the installer's command line."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--hero", action="append", choices=[*HEROES, "all"], metavar="CODENAME",
                        help="a hero whose voice to download, by codename as in config/heroes.yaml; repeat for more, "
                             "or `all` (default: as last time, and all of them the first time)")
    parser.add_argument("--game-hero", choices=[*HEROES, "none"], metavar="CODENAME",
                        help="the voice for a player whose hero is not known, or `none` for not speaking "
                             "such messages (the default)")
    parser.add_argument("--volume", type=int, metavar="N",
                        help="loudness, 0 to 100: the same setting as the slider under Audio in the game's settings")
    parser.add_argument("--voices", type=int, metavar="N",
                        help="how many heroes' voices to keep on the graphics card at once (default 12, a full "
                             "match). 0: what suits the card in use each time the voices start, 1, 6 or 12 by "
                             "its memory; the wizard's recommended line means this")
    parser.add_argument("--gpu", choices=["nvidia", "amd", "cpu"],
                        help="the make of graphics card to install for (default: what is found)")
    parser.add_argument("--no-autostart", action="store_true", help="leave starting `dlv-chat` to you")
    parser.add_argument("--no-addon", action="store_true",
                        help="leave the game's folder as it is: the voices are set up, but the game's chat is not spoken")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--train", action="store_true",
                        help="train the chosen heroes' voices on this PC and download none. A voice takes about "
                             f"{TRAIN_MINUTES} minutes and a large graphics card, {TRAIN_CARD_GIB} GB of video "
                             "memory or more; voices that are here already are left as they are")
    source.add_argument("--download", action="store_true",
                        help="download the published voices: the default, and how to go back after --train")
    parser.add_argument("--start-training", action="store_true",
                        help="with --train: start the training when the rest is installed, without asking")
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--gui", action="store_true", help="the wizard in a window instead of in the terminal")
    how.add_argument("--plain", action="store_true", help="no wizard: plain text, asking before the two big steps")
    how.add_argument("--yes", action="store_true", help="no wizard, and do not ask before downloading or "
                                                        "changing the game's files")
    how.add_argument("--update", action="store_true",
                     help="bring an installed mod up to date with the choices made before, asking nothing")
    return parser


def main() -> None:
    """Run the installer: the wizard where one suits, else the steps in plain text."""
    parser = arguments_parser()
    args = parser.parse_args()

    before = saved_choices()
    # Where the voices come from is as last time unless it is said: an update must not download
    # 14 GB of voices that someone chose to train.
    args.train = args.train or (before["train"] and not args.download)
    if args.start_training and not args.train:
        parser.error("--start-training goes with --train")
    if args.update:
        if not was_installed():
            raise SystemExit("Nothing is installed here yet. Run ./install.sh (install.bat on Windows) first: "
                             "it asks what you want.")
        args.yes = True
        args.no_addon = args.no_addon or not before["addon"]  # what was left out then stays out now
        args.no_autostart = args.no_autostart or not before["autostart"]
    ended = open_wizard(args)
    if ended is not None:
        raise SystemExit(ended)

    game_dir = find_game_dir()  # before anything is downloaded: without the game there is no point
    chosen = chosen_heroes(args.hero)
    announce_step(STEPS[0])
    ensure_ffmpeg()
    if engine.is_installed() and not args.gpu:
        print("up to date")
    else:
        engine.setup(args.gpu)
    announce_step(STEPS[1])
    untrained = to_be_trained(chosen) if args.train else []
    if not args.train:
        get_voices(args.yes, chosen)
    remember(chosen, not args.no_addon, not args.no_autostart, args.train)
    announce_step(STEPS[2])
    get_lines(game_dir, untrained)
    announce_step(STEPS[3])
    if args.volume is not None:
        addon.set_volume(args.volume)  # before the add-on is built: the slider's first position is written into it
    if args.no_addon:
        print("skipped (--no-addon): the game's folder is left as it is")
    else:
        put_in_game(game_dir, args.yes)
    announce_step(STEPS[4])
    if args.no_autostart:
        print("skipped (--no-autostart): start it yourself with  uv run dlv-chat")
    else:
        autostart.install({"game_hero": args.game_hero, "voices": args.voices})
    announce_step(REPORT)
    report(game_dir, chosen, args.train)
    if untrained:
        # Asked for by itself, and only of someone who is there to answer: --yes agrees to downloads
        # and to the add-on, not to days of training.
        if args.start_training or (not args.yes and at_terminal() and agreed(
                f"\nStart training {plural(len(untrained), 'voice')} now "
                f"({training_time(len(untrained))}, on a large graphics card)?", False)):
            print("\n" + start_training(untrained)[1])
        else:
            print(f"{TRAIN_HINT} run the installer again and start the training at its end, or\n"
                  f"  uv run dlv-add-hero {' '.join(untrained)} --background")


if __name__ == "__main__":
    main()

"""Put the mod into the game, or bring an installed one up to date, on Linux and Windows.

    uv run dlv-install [--game-hero CODENAME] [--volume N] [--voices N]
                       [--gpu nvidia|amd|cpu] [--no-autostart] [--yes]

Run it once to install, and again after anything changes: a Deadlock update,
new code, new voices, an edit to heroes.py. It skips what is done already and
remembers the options from last time.

    1. the speech engine               dlv-setup
    2. the voices                      dlv-download, if any are missing
    3. each hero's lines               dlv-extract, from your own copy of the game
    4. the add-on                      dlv-addon build + install (only with the game closed)
    5. starting with the game          dlv-autostart install, which also restarts the
                                       watcher: how new code and voices get used
    6. a report of what is installed

To take it out of the game again: uv run dlv-autostart remove, then uv run dlv-addon remove
"""

from __future__ import annotations

import argparse
import sys

from . import addon, autostart, engine, weights
from .dataset import dataset_dir
from .extract import extract, write_game_terms
from .gsv import GsvServer
from .heroes import HEROES
from .paths import MODELS_DIR, find_game_dir
from .system import ensure_ffmpeg


def _agreed(question: str, yes: bool) -> bool:
    if yes:
        return True
    if not sys.stdin or not sys.stdin.isatty():
        print(f"{question} Not without a yes: run this in a terminal, or pass --yes.")
        return False
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


def _voiced() -> list[str]:
    return [hero for hero in HEROES if GsvServer.weights(hero)[2]]


def _step(text: str) -> None:
    print(f"\n== {text}", flush=True)


def get_voices(yes: bool) -> None:
    """Download the voices that are missing or from an older release. Ones trained here are left alone."""
    voiced = _voiced()
    wanted = [hero for hero in HEROES if hero not in voiced] + weights.behind(voiced)
    if not wanted:
        print("up to date")
        return
    size = f"about {len(wanted) * 0.33:.1f} GB"
    if _agreed(f"{len(wanted)} of {len(HEROES)} voices are missing or out of date ({size}). Download them?", yes):
        weights.download(wanted)
    else:
        print("Left as they are; `uv run dlv-download` gets them later.")


def get_lines(game_dir) -> None:
    """Extract the lines of every hero who has a voice and no lines yet."""
    wanted = [hero for hero in _voiced() if not (dataset_dir(hero) / "manifest.jsonl").is_file()]
    if not wanted:
        print("up to date")
        return
    for number, hero in enumerate(wanted, 1):
        print(f"[{number}/{len(wanted)}] {HEROES[hero]['name']}", flush=True)
        extract(hero, game_dir)
    write_game_terms(game_dir)


def put_in_game(game_dir, yes: bool) -> None:
    if addon.game_is_running():
        print("Deadlock is running, and it reads the add-on only when it starts: left as it is.\n"
              "Close the game and run this again if the game or the add-on has changed.")
        return
    addon.build(game_dir)
    if not addon.is_installed():  # agreed to once already if it is: this is the update
        print(addon.WARNING)
        if not _agreed("\nInstall the add-on?", yes):
            print("The add-on was not installed, so the game's chat is not spoken.")
            return
    addon.install(game_dir)


def report(game_dir) -> None:
    addon.status(game_dir)
    autostart.status()
    voiced = _voiced()
    missing = [HEROES[hero]["name"] for hero in HEROES if hero not in voiced]
    unlisted = sorted(folder.name for folder in MODELS_DIR.glob("*")
                      if folder.name not in HEROES and not folder.name.startswith("ratking-")
                      and GsvServer.weights(folder.name)[2])
    print(f"Voices: {len(voiced)} ({', '.join(HEROES[hero]['name'] for hero in voiced)})")
    if missing:
        print(f"No voice yet, so not spoken: {', '.join(missing)}  (uv run dlv-download, or train them)")
    if unlisted:
        print(f"Trained but not set up in heroes.py, so not used: {', '.join(unlisted)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--game-hero", choices=[*HEROES, "none"], metavar="CODENAME",
                        help="the voice for a player whose hero is not known, or `none` for not speaking "
                             "such messages (the default)")
    parser.add_argument("--volume", type=int, metavar="N",
                        help="loudness, 0 to 100: the same setting as the slider under Audio in the game's settings")
    parser.add_argument("--voices", type=int, metavar="N",
                        help="how many heroes' voices to keep on the graphics card at once (default 12, a full match)")
    parser.add_argument("--gpu", choices=["nvidia", "amd", "cpu"],
                        help="the make of graphics card to install for (default: what is found)")
    parser.add_argument("--no-autostart", action="store_true", help="leave starting `dlv-chat` to you")
    parser.add_argument("--yes", action="store_true", help="do not ask before downloading or changing the game's files")
    args = parser.parse_args()

    game_dir = find_game_dir()  # before anything is downloaded: without the game there is no point
    _step("Speech engine")
    ensure_ffmpeg()
    if engine.is_installed() and not args.gpu:
        print("up to date")
    else:
        engine.setup(args.gpu)
    _step("Voices")
    get_voices(args.yes)
    _step("Heroes' lines from the game")
    get_lines(game_dir)
    _step("Add-on")
    put_in_game(game_dir, args.yes)
    if args.volume is not None:
        addon.set_volume(args.volume)
    _step("Starting with the game")
    if args.no_autostart:
        print("skipped (--no-autostart): start it yourself with  uv run dlv-chat")
    else:
        autostart.install({"game_hero": args.game_hero, "voices": args.voices})
    _step("What is installed")
    report(game_dir)


if __name__ == "__main__":
    main()

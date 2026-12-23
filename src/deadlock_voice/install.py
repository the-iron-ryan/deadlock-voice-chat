"""Put the mod into the game, or bring an installed one up to date, on Linux and Windows.

    ./install.sh, or install.bat on Windows      the same, and fetches uv if it is missing
    uv run dlv-install [--hero CODENAME ...] [--voices N] [--game-hero CODENAME]
                       [--volume N] [--gpu nvidia|amd|cpu] [--no-autostart]
                       [--no-addon] [--gui | --plain | --yes | --update]

In a terminal it opens a wizard (tui.py): which heroes' voices to fetch, how
many to keep on the graphics card, and the rest of the options, then the steps
below with their progress. `--gui` opens the same pages in a window (gui.py).
`--plain` and `--yes` print the steps as plain text, which is also what the
wizard and the window run underneath (wizard.py), so there is one installer.

Run it once to install, and again after anything changes: a Deadlock update,
new code, new voices, an edit to heroes.py. It skips what is done already and
remembers the options from last time. `--update` (scripts/update.sh) is that
second run with nothing asked.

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
import json
import shutil
import sys

from . import addon, autostart, engine, weights
from .dataset import dataset_dir
from .extract import extract, write_game_terms
from .gpu import VOICE_TIERS, recommended_voices  # noqa: F401  (how many voices suit a card: asked for here too)
from .gsv import GSV_PYTHON, VOICE_BYTES, GsvServer
from .heroes import HEROES
from .paths import MODELS_DIR, find_game_dir
from .system import ensure_ffmpeg

# The steps, as `_step` prints them: the wizard follows the installation by these lines.
STEPS = ("Speech engine", "Voices", "Heroes' lines from the game", "Add-on", "Starting with the game")
REPORT = "What is installed"

# What was chosen last time, for the wizard to start from and `--update` to go by:
# {"heroes": null for all of them or a list of codenames, "addon": bool, "autostart": bool}.
_CHOICES = addon.ADDON_DIR / "install.json"

_FIRST_VOICE = int(2.3 * 2**30)  # the server while it speaks with one voice (docs/in-game.md)


def voices_memory(voices: int) -> int:
    """Bytes of video memory the voices take while speaking, with this many kept loaded."""
    return _FIRST_VOICE + (voices - 1) * VOICE_BYTES


def saved_choices() -> dict:
    """What was chosen last time; where nothing was, all heroes, with the add-on and the autostart."""
    try:
        saved = json.loads(_CHOICES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    heroes = saved.get("heroes") if isinstance(saved, dict) else None
    return {"heroes": [hero for hero in heroes if hero in HEROES] if isinstance(heroes, list) else None,
            "addon": saved.get("addon") is not False, "autostart": saved.get("autostart") is not False}


def saved_heroes() -> list[str] | None:
    """The heroes chosen last time, without any that are gone from heroes.py; None for all of them."""
    return saved_choices()["heroes"]


def remember(heroes: list[str] | None, with_addon: bool = True, with_autostart: bool = True) -> None:
    _CHOICES.parent.mkdir(parents=True, exist_ok=True)
    _CHOICES.write_text(json.dumps({"heroes": heroes, "addon": with_addon, "autostart": with_autostart},
                                   indent=1) + "\n", encoding="utf-8")


def chosen_heroes(asked: list[str] | None) -> list[str] | None:
    """The heroes to fetch voices for: as asked with --hero, else as last time. None is all of them,
    which then includes heroes that a later version adds."""
    if not asked:
        return saved_heroes()
    return None if "all" in asked else [hero for hero in HEROES if hero in asked]


def wanted_voices(chosen: list[str] | None, voiced: list[str], behind: list[str]) -> list[str]:
    """What to download: the chosen heroes without a voice, and those whose download is an older release."""
    chosen = list(HEROES) if chosen is None else chosen
    return [hero for hero in chosen if hero not in voiced] + [hero for hero in behind if hero in chosen]


def was_installed() -> bool:
    """True if this copy has been installed before, even in part."""
    return addon.is_installed() or autostart.is_set_up() or GSV_PYTHON.is_file()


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


def get_voices(yes: bool, chosen: list[str] | None = None) -> None:
    """Download the chosen heroes' voices that are missing or from an older release.

    Voices trained here are left alone, and so is every voice that is here
    already and was not chosen: nothing is ever deleted.
    """
    voiced = _voiced()
    wanted = wanted_voices(chosen, voiced, weights.behind(voiced))
    if not wanted:
        print("up to date")
        return
    of = len(HEROES) if chosen is None else len(chosen)
    size = f"about {len(wanted) * weights.VOICE_DOWNLOAD / 1e9:.1f} GB"
    if _agreed(f"{len(wanted)} of {of} voices are missing or out of date ({size}). Download them?", yes):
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


def report(game_dir, chosen: list[str] | None = None) -> None:
    addon.status(game_dir)
    autostart.status()
    voiced = _voiced()
    without = [hero for hero in HEROES if hero not in voiced]
    left_out = [HEROES[hero]["name"] for hero in without if chosen is not None and hero not in chosen]
    missing = [HEROES[hero]["name"] for hero in without if chosen is None or hero in chosen]
    unlisted = sorted(folder.name for folder in MODELS_DIR.glob("*")
                      if folder.name not in HEROES and not folder.name.startswith("ratking-")
                      and GsvServer.weights(folder.name)[2])
    print(f"Voices: {len(voiced)} ({', '.join(HEROES[hero]['name'] for hero in voiced)})")
    if left_out:
        print(f"Not chosen, so not spoken: {', '.join(left_out)}  (run the installer again to add them)")
    if missing:
        print(f"No voice yet, so not spoken: {', '.join(missing)}  (uv run dlv-download, or train them)")
    if unlisted:
        print(f"Trained but not set up in heroes.py, so not used: {', '.join(unlisted)}")


def _wizard(args: argparse.Namespace) -> int | None:
    """Open the window or the terminal wizard, if one was asked for or suits where this runs.

    Returns how it ended, or None where the plain steps below are to run instead.
    """
    if args.gui:
        from . import gui
        return gui.run(args)
    if args.yes or args.plain or not (sys.stdin and sys.stdin.isatty() and sys.stdout.isatty()):
        return None
    width, height = shutil.get_terminal_size()
    if width < 80 or height < 24:
        print(f"This terminal is {width} by {height} characters, too small for the wizard (80 by 24): "
              "carrying on in plain text.\n")
        return None
    from . import tui
    return tui.run(args)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--hero", action="append", choices=[*HEROES, "all"], metavar="CODENAME",
                        help="a hero whose voice to download, by codename as in heroes.py; repeat for more, "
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
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--gui", action="store_true", help="the wizard in a window instead of in the terminal")
    how.add_argument("--plain", action="store_true", help="no wizard: plain text, asking before the two big steps")
    how.add_argument("--yes", action="store_true", help="no wizard, and do not ask before downloading or "
                                                        "changing the game's files")
    how.add_argument("--update", action="store_true",
                     help="bring an installed mod up to date with the choices made before, asking nothing")
    args = parser.parse_args()

    if args.update:
        if not was_installed():
            raise SystemExit("Nothing is installed here yet. Run ./install.sh (install.bat on Windows) first: "
                             "it asks what you want.")
        args.yes = True
        before = saved_choices()  # what was left out then stays out now
        args.no_addon = args.no_addon or not before["addon"]
        args.no_autostart = args.no_autostart or not before["autostart"]
    ended = _wizard(args)
    if ended is not None:
        raise SystemExit(ended)

    game_dir = find_game_dir()  # before anything is downloaded: without the game there is no point
    chosen = chosen_heroes(args.hero)
    _step(STEPS[0])
    ensure_ffmpeg()
    if engine.is_installed() and not args.gpu:
        print("up to date")
    else:
        engine.setup(args.gpu)
    _step(STEPS[1])
    get_voices(args.yes, chosen)
    remember(chosen, not args.no_addon, not args.no_autostart)
    _step(STEPS[2])
    get_lines(game_dir)
    _step(STEPS[3])
    if args.no_addon:
        print("skipped (--no-addon): the game's folder is left as it is")
    else:
        put_in_game(game_dir, args.yes)
    if args.volume is not None:
        addon.set_volume(args.volume)
    _step(STEPS[4])
    if args.no_autostart:
        print("skipped (--no-autostart): start it yourself with  uv run dlv-chat")
    else:
        autostart.install({"game_hero": args.game_hero, "voices": args.voices})
    _step(REPORT)
    report(game_dir, chosen)


if __name__ == "__main__":
    main()

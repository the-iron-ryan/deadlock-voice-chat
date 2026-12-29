"""The in-game add-on: the game's chat layout with one script added, packed as a VPK.
The settings menu gets one more slider the same way: how loud the chat is spoken.

    uv run dlv-addon build      make it from your own copy of the game
    uv run dlv-addon install    put it in the game's addons folder (asks first)
    uv run dlv-addon remove     take it out again
    uv run dlv-addon status     what is built and what is installed

What the script does and why it is done this way is in docs/in-game.md. The
add-on is built on your machine from the chat layout your game ships, so no
game file is distributed with this project, and a game update that changes
the layout is noticed at build time instead of in the middle of a match.

File formats. A compiled Panorama resource is a 32-byte header and the source
text; a single-file VPK is a directory tree and the files end to end. Both
are described by ValveResourceFormat (https://valveresourceformat.github.io)
and were worked out for Deadlock by Vergir/deadlock-4x3-fix-hud-resize and
zerogenkei-max/DeadLock-Chat-Mod (both MIT), whose notes this follows.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from collections import defaultdict
from pathlib import Path
from typing import Literal, TypedDict
from xml.etree import ElementTree

from . import config
from .files import read_json, write_json
from .paths import DATA_DIR, PROJECT_ROOT, find_game_dir
from .s2v import ensure_s2v
from .system import running_programs

SETTINGS = config.load("addon")

SOURCE_DIR: Path = PROJECT_ROOT / "addon"
ADDON_DIR: Path = DATA_DIR / "addon"
VPK: Path = ADDON_DIR / "dlv_chat.vpk"
RECORD_FILE: Path = ADDON_DIR / "installed.json"
CHAT_LAYOUT: str = "panorama/layout/chat"
SETTINGS_LAYOUT: str = "panorama/layout/popups/popup_settings"
PORT: int = config.load("voice")["chat_port"]

GAME_PROGRAMS: frozenset[str] = frozenset(config.words(SETTINGS["game"]["programs"]))
ADDONS_PATH: str = SETTINGS["gameinfo"]["addons_path"]
ADDED_LINES: dict[str, tuple[str, ...]] = {
    folder: tuple(lines) for folder, lines in SETTINGS["gameinfo"]["added_lines"].items()}
SLIDER_ID: str = SETTINGS["slider"]["id"]
SLIDER_AFTER: str = SETTINGS["slider"]["after"]
# How the add-on's first script begins, which is also how a VPK is known to be this add-on.
BOOT_START: str = "var DlvBoot = "
DEFAULT_VOLUME: int = SETTINGS["slider"]["default_volume"]


class InstallRecord(TypedDict, total=False):
    """What installed.json remembers of the add-on's place in the game."""

    vpk: str
    added_search_path: bool
    game_build: str


class BuildRecord(TypedDict):
    """What build.json says of the add-on that was last built."""

    game_build: str
    layout_sha256: str
    port: int
    debug: bool
    volume_slider: bool
    files: list[str]


def layout_markup(name: str) -> str:
    """Read a piece of layout from addon/panorama/layout/ as the single line that goes into the game's layout.

    The file's comments are dropped and its lines are joined without their
    indentation, so that the file can be laid out to be read.
    """
    text = (SOURCE_DIR / "panorama" / "layout" / name).read_text(encoding="utf-8")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    return "".join(line.strip() for line in text.splitlines())


CHAT_SCRIPTS: str = layout_markup("chat_scripts.xml")
SETTINGS_SCRIPTS: str = layout_markup("settings_scripts.xml")
VOLUME_SLIDER: str = layout_markup("volume_slider.xml").format(slider_id=SLIDER_ID)


def resource(text: str, kind: Literal["xml", "vts"]) -> bytes:
    """Compile `text` as a Panorama resource: a layout ("xml") or a script ("vts")."""
    raw = text.encode("utf-8")
    # Layouts carry a checksum of their text; scripts are the text alone.
    payload = raw if kind == "vts" else struct.pack("<IH", zlib.crc32(raw), 0) + raw
    version = 2 if kind == "vts" else 3
    # Resource header (version 12) with a single block, DATA, which follows it.
    return struct.pack("<IHHII4sII", 32 + len(payload), 12, version, 8, 1,
                       b"DATA", 12, len(payload)) + b"\0" * 4 + payload


def pack(files: dict[str, bytes], output: Path) -> None:
    """Write `files`, contents keyed by their path inside the archive, as a single-file VPK of version 1."""
    by_type: dict[str, dict[str, list[tuple[str, int, int, int]]]] = defaultdict(lambda: defaultdict(list))
    data = bytearray()
    for name, content in sorted(files.items()):
        path = Path(name)
        by_type[path.suffix[1:]][path.parent.as_posix()].append(
            (path.stem, zlib.crc32(content), len(data), len(content)))
        data += content
    tree = bytearray()
    for extension, folders in sorted(by_type.items()):
        tree += extension.encode() + b"\0"
        for folder, entries in sorted(folders.items()):
            tree += folder.encode() + b"\0"
            for stem, crc, offset, size in entries:
                # checksum, no preloaded bytes, "in this file", offset, length, end mark
                tree += stem.encode() + b"\0" + struct.pack("<IHHIIH", crc, 0, 0x7FFF, offset, size, 0xFFFF)
            tree += b"\0"
        tree += b"\0"
    tree += b"\0"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(struct.pack("<III", 0x55AA1234, 1, len(tree)) + bytes(tree) + bytes(data))


def game_layout(game_dir: Path, layout: str = CHAT_LAYOUT) -> str:
    """Decompile a layout, the chat panel's unless another is named, from your copy of the game to XML."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            [str(ensure_s2v()), "-i", str(game_dir / "pak01_dir.vpk"), "-o", tmp, "-d",
             "-f", layout + ".vxml_c", "-q"],
            check=True, stdout=subprocess.DEVNULL,
        )
        text = (Path(tmp) / (layout + ".xml")).read_text(encoding="utf-8")
    # The decompiler signs its output with a comment; the layout starts at <root>.
    return text[text.index("<root"):].replace("\r\n", "\n")


def with_scripts(layout: str, scripts: str) -> str:
    """Put a `<scripts>` block in front of the layout's snippets, and check that the result is still well formed."""
    hooked = layout.replace("<snippets>", scripts + "\n\t<snippets>")
    ElementTree.fromstring(hooked)
    return hooked


def hook_layout(layout: str) -> str:
    """Include the add-on's scripts in the chat `layout`, and change nothing else.

    Raises
    ------
    SystemExit
        If the layout is not the one this add-on was written for.
    """
    if layout.count("<snippets>") != 1 or 'id="ChatMessages"' not in layout:
        raise SystemExit(
            "The game's chat layout is not what this add-on was written for (a game update?).\n"
            "Nothing was built. The layout has to be looked at before the add-on is used again."
        )
    return with_scripts(layout, CHAT_SCRIPTS)


def hook_settings(layout: str) -> str:
    """Add the chat-voices slider under Audio > Volume in the settings menu's `layout`.

    Raises
    ------
    ValueError
        If the menu is not built the way this expects: the add-on is then made
        without the slider, and chat is spoken all the same.
    """
    row_end = "</PopupSettingsSettingsRow>"
    if (layout.count(SLIDER_AFTER) != 1 or layout.count("<snippets>") != 1 or "<scripts" in layout
            or SLIDER_ID in layout):
        raise ValueError("the settings menu is not laid out as this add-on expects (a game update?)")
    anchor = layout.index(SLIDER_AFTER)
    after = layout.find(row_end, anchor)
    if after < 0:
        raise ValueError("the settings menu's volume sliders are not in rows any more")
    after += len(row_end)
    line = layout[layout.rfind("\n", 0, anchor) + 1:]
    indent = line[:len(line) - len(line.lstrip(" \t"))][:-1]  # the anchor's line, one level out: its row's
    return with_scripts(layout[:after] + "\n" + indent + VOLUME_SLIDER + layout[after:], SETTINGS_SCRIPTS)


def volume_file() -> Path:
    """Where the loudness is kept, for the server, the watcher and the installer alike."""
    return ADDON_DIR / "volume"


def as_volume(value: int | str) -> int:
    """Hold a loudness to the slider's range, 0 to 100."""
    return max(0, min(100, int(value)))


def volume() -> int:
    """How loud the game's chat is spoken, 0 to 100: what the settings slider or `--volume` last said."""
    try:
        return as_volume(volume_file().read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return DEFAULT_VOLUME


def set_volume(value: int) -> int:
    """Remember `value`, held to 0-100, as the loudness, and return it."""
    value = as_volume(value)
    ADDON_DIR.mkdir(parents=True, exist_ok=True)
    volume_file().write_text(f"{value}\n", encoding="utf-8")
    return value


def token() -> str:
    """The secret the add-on shows the local server, so nothing else can make it speak."""
    path = ADDON_DIR / "token"
    if not path.is_file():
        ADDON_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_urlsafe(16), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()


def game_build(game_dir: Path) -> str:
    """The game's build number from its steam.inf, or "unknown"."""
    match = re.search(r"ClientVersion=(\d+)", (game_dir / "steam.inf").read_text(errors="replace"))
    return match.group(1) if match else "unknown"


def build(game_dir: Path, port: int = PORT, debug: bool = True) -> Path:
    """Build data/addon/dlv_chat.vpk from the game's chat and settings layouts and addon/.

    Parameters
    ----------
    port : int
        The port the voice server listens on, which the add-on's scripts call.
    debug : bool
        Whether the first few messages carry a description of each row's panels.
    """
    layout = game_layout(game_dir)
    # The loudness as it stands now is what the slider shows until the server has answered.
    boot = BOOT_START + json.dumps({"port": port, "token": token(), "debug": debug,
                                          "volume": volume()}) + ";"
    files = {
        CHAT_LAYOUT + ".vxml_c": resource(hook_layout(layout), "xml"),
        "panorama/scripts/dlv_boot.vts_c": resource(boot, "vts"),
    }
    scripts = {script.stem: script.read_text(encoding="utf-8")
               for script in sorted((SOURCE_DIR / "panorama" / "scripts").glob("*.vts"))}
    try:
        files[SETTINGS_LAYOUT + ".vxml_c"] = resource(hook_settings(game_layout(game_dir, SETTINGS_LAYOUT)), "xml")
        no_slider = ""
    except (ValueError, OSError, subprocess.CalledProcessError) as problem:
        no_slider = str(problem)
        del scripts["dlv_settings"]
    for name, text in scripts.items():
        files[f"panorama/scripts/{name}.vts_c"] = resource(text, "vts")
    pack(files, VPK)
    record: BuildRecord = {
        "game_build": game_build(game_dir),
        "layout_sha256": hashlib.sha256(layout.encode()).hexdigest(),
        "port": port, "debug": debug, "volume_slider": not no_slider, "files": sorted(files),
    }
    write_json(ADDON_DIR / "build.json", record)
    if no_slider:
        print(f"Built without the volume slider in the game's settings: {no_slider}.\n"
              f"Chat is spoken as before; set the loudness with `dlv-install --volume N`.")
    return VPK


def uncommented(line: str) -> str:
    """A line of gameinfo.gi without its `//` comment."""
    return line.split("//", 1)[0]


def search_path_entry(line: str) -> tuple[str, str] | None:
    """Read a search-path line: ("game", "citadel") for `Game citadel`, and None for anything else."""
    parts = uncommented(line).replace('"', "").split()
    return (parts[0].lower(), parts[1].lower()) if len(parts) == 2 else None


def search_path_lines(lines: list[str]) -> range:
    """The lines of gameinfo.gi inside its SearchPaths block.

    Raises
    ------
    SystemExit
        If the file has no such block.
    """
    for start, line in enumerate(lines):
        if uncommented(line).strip() == "SearchPaths":
            end = next(n for n in range(start, len(lines)) if uncommented(lines[n]).strip() == "}")
            return range(start + 1, end)
    raise SystemExit("gameinfo.gi has no SearchPaths block: this is not the file it used to be.")


def with_addons_path(gameinfo: str) -> str | None:
    """Add the addons folder to the search paths of gameinfo.gi.

    Returns
    -------
    str or None
        The new text of the file, or None if the folder is there already.

    Raises
    ------
    SystemExit
        If the file does not list the search paths the added lines go in front of.
    """
    lines = gameinfo.splitlines(keepends=True)
    block = search_path_lines(lines)
    if any(search_path_entry(lines[n]) == ("game", ADDONS_PATH) for n in block):
        return None
    out: list[str] = []
    done: set[str] = set()
    for n, line in enumerate(lines):
        entry = search_path_entry(line) if n in block else None
        if entry and entry[0] == "game" and entry[1] in ADDED_LINES and entry[1] not in done:
            done.add(entry[1])
            indent = line[: len(line) - len(line.lstrip())]
            ending = "\r\n" if line.endswith("\r\n") else "\n"
            out += [indent + added + ending for added in ADDED_LINES[entry[1]]]
        out.append(line)
    if done != set(ADDED_LINES):
        raise SystemExit("gameinfo.gi does not list the search paths it used to (Game citadel, Game core).\n"
                         "Nothing was changed.")
    return "".join(out)


def without_addons_path(gameinfo: str) -> str:
    """Take the lines that `with_addons_path` adds out of gameinfo.gi again."""
    lines = gameinfo.splitlines(keepends=True)
    block = search_path_lines(lines)
    added = {search_path_entry(line) for group in ADDED_LINES.values() for line in group}
    return "".join(line for n, line in enumerate(lines) if not (n in block and search_path_entry(line) in added))


def read_gameinfo(game_dir: Path) -> str:
    """The game's gameinfo.gi, with its line endings as they are in the file."""
    return (game_dir / "gameinfo.gi").read_bytes().decode("utf-8")


def write_gameinfo(game_dir: Path, text: str) -> None:
    """Write gameinfo.gi back, with the line endings `text` has."""
    (game_dir / "gameinfo.gi").write_bytes(text.encode("utf-8"))


def game_is_running() -> bool:
    """True if a program running on this machine is the game."""
    return not GAME_PROGRAMS.isdisjoint(running_programs())


def read_record() -> InstallRecord:
    """What was written down at the last install, or nothing if the add-on is not installed.

    A record that is there but cannot be read raises `ValueError`: taking it for
    "not installed" would leave the add-on in the game and install a second copy.
    """
    return read_json(RECORD_FILE, {})


def is_installed() -> bool:
    """True if the add-on was put into the game before, and so agreed to."""
    return RECORD_FILE.is_file()


def is_this_addon(vpk: Path) -> bool:
    """True if `vpk` is a build of this add-on, whichever install of the mod made it."""
    try:
        return BOOT_START.encode() in vpk.read_bytes()
    except OSError:
        return False


def install(game_dir: Path) -> None:
    """Copy the VPK into the game's addons folder and make the game look there.

    A copy of this add-on that another install of the mod left there (one in
    a folder since deleted, say) is replaced: the game would use only one of
    the two, and the other install's carries a token this one does not accept.

    Raises
    ------
    SystemExit
        If the game is running, nothing was built, or gameinfo.gi cannot be
        patched; nothing has been changed in the last case.
    """
    if game_is_running():
        raise SystemExit("Deadlock is running. Close it first: it reads these files only at start.")
    if not VPK.is_file():
        raise SystemExit("Nothing to install: run `dlv-addon build` first.")
    addons = game_dir / "addons"
    addons.mkdir(exist_ok=True)
    record = read_record()
    # The game loads addons named pak01_dir.vpk to pak99_dir.vpk. Keep our slot
    # if we have one; otherwise take the first that is free.
    target = Path(record["vpk"]) if record.get("vpk") else None
    if target is not None and target.parent != addons:
        target = None
    earlier = [p for p in sorted(addons.glob("pak*_dir.vpk")) if p != target and is_this_addon(p)]
    if target is None and earlier:
        target = earlier.pop(0)
    if target is None:
        taken = {p.name for p in addons.glob("pak*_dir.vpk")}
        target = next(addons / f"pak{n:02d}_dir.vpk" for n in range(1, 100) if f"pak{n:02d}_dir.vpk" not in taken)
    others = sorted(p.name for p in addons.glob("*.vpk") if p != target and p not in earlier)
    original = read_gameinfo(game_dir)
    patched = with_addons_path(original)  # stops here, with nothing changed, if it cannot be read
    shutil.copy2(VPK, target)
    for copy in earlier:
        copy.unlink()
        print(f"Removed {copy.name}: an earlier copy of this add-on, left by another install of the mod")
    added = record.get("added_search_path", False)
    if patched is not None:
        backup = ADDON_DIR / f"gameinfo.gi.before-{game_build(game_dir)}"
        if not backup.is_file():
            backup.write_bytes(original.encode("utf-8"))
        write_gameinfo(game_dir, patched)
        added = True
    record = {"vpk": str(target), "added_search_path": added, "game_build": game_build(game_dir)}
    write_json(RECORD_FILE, record)
    print(f"Installed {target}")
    print("gameinfo.gi: " + ("addons folder added to the search paths (original kept in data/addon/)"
                             if patched is not None else "already looks in the addons folder"))
    if others:
        print(f"Other add-ons are installed ({', '.join(others)}). One that also replaces the chat "
              f"layout would conflict with this.")


def remove(game_dir: Path) -> None:
    """Take the VPK out, and the search path too if this put it there and nothing else needs it.

    Raises
    ------
    SystemExit
        If the game is running.
    """
    if game_is_running():
        raise SystemExit("Deadlock is running. Close it first.")
    record = read_record()
    if not record.get("vpk"):
        print("Not installed.")
        return
    Path(record["vpk"]).unlink(missing_ok=True)
    print(f"Removed {record['vpk']}")
    addons = game_dir / "addons"
    if record.get("added_search_path") and not any(addons.glob("*.vpk")):
        write_gameinfo(game_dir, without_addons_path(read_gameinfo(game_dir)))
        print("gameinfo.gi: addons folder taken out of the search paths")
        if addons.is_dir() and not any(addons.iterdir()):
            addons.rmdir()
    RECORD_FILE.unlink(missing_ok=True)


def status(game_dir: Path) -> None:
    """Print what is built, what is installed and whether the game still looks in the addons folder."""
    current = game_build(game_dir)
    print(f"Game: build {current} at {game_dir}")
    info: BuildRecord | None = read_json(ADDON_DIR / "build.json")
    if info is not None:
        stale = "" if info["game_build"] == current else "  <- the game has updated since: build again"
        print(f"Built: {VPK} for game build {info['game_build']}, port {info['port']}"
              f"{', debug' if info['debug'] else ''}"
              f"{', with the volume slider' if info.get('volume_slider') else ', no volume slider'}{stale}")
    else:
        print("Built: no")
    record = read_record()
    installed = record.get("vpk") and Path(record["vpk"]).is_file()
    print(f"Installed: {record['vpk'] if installed else 'no'}")
    looks = with_addons_path(read_gameinfo(game_dir)) is None
    print(f"gameinfo.gi looks in the addons folder: {'yes' if looks else 'no'}"
          + ("  <- a game update reset it: install again" if installed and not looks else ""))


WARNING: str = """\
This puts an unofficial interface add-on into your copy of Deadlock:

  - one VPK in game/citadel/addons, replacing the chat panel's layout with the
    same layout plus a script that reports chat messages to this machine only,
    and the settings menu's layout with the same plus one volume slider
  - five lines in game/citadel/gameinfo.gi so the game looks in that folder
    (the original file is kept in data/addon/)

It does not inject code, read the game's memory or touch the network beyond
127.0.0.1, and add-ons of this kind are widely used. Valve has not approved
them, though, and nobody can promise it never will object.
`dlv-addon remove` undoes both changes."""


def main() -> None:
    """Run `dlv-addon`: build, install, remove or report on the add-on."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=["build", "install", "remove", "status"])
    parser.add_argument("--game-dir", type=Path, help=".../Deadlock/game/citadel (auto-detected)")
    parser.add_argument("--port", type=int, default=PORT, help="port `dlv-chat` listens on")
    parser.add_argument("--no-debug", action="store_true",
                        help="build without the description of each row's panels that the first "
                             "few messages carry (useful while this is being tried out)")
    parser.add_argument("--yes", action="store_true", help="install without asking")
    args = parser.parse_args()
    game_dir = args.game_dir or find_game_dir()
    if args.action == "build":
        path = build(game_dir, args.port, debug=not args.no_debug)
        print(f"Built {path} ({path.stat().st_size} bytes) for game build {game_build(game_dir)}")
    elif args.action == "install":
        if not args.yes:
            print(WARNING)
            if not sys.stdin.isatty():
                raise SystemExit("\nNot installing without a yes: run this in a terminal, or pass --yes.")
            if input("\nInstall? [y/N] ").strip().lower() not in ("y", "yes"):
                raise SystemExit("Nothing installed.")
        install(game_dir)
    elif args.action == "remove":
        remove(game_dir)
    else:
        status(game_dir)

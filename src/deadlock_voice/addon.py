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
from xml.etree import ElementTree

from .paths import DATA_DIR, PROJECT_ROOT, find_game_dir
from .s2v import ensure_s2v

_SOURCE = PROJECT_ROOT / "addon"
ADDON_DIR = DATA_DIR / "addon"
VPK = ADDON_DIR / "dlv_chat.vpk"
_RECORD = ADDON_DIR / "installed.json"
_LAYOUT = "panorama/layout/chat"
_SETTINGS_LAYOUT = "panorama/layout/popups/popup_settings"
_SEARCH_PATH = "citadel/addons"
PORT = 8765

_HOOK = ('<scripts><include src="s2r://panorama/scripts/dlv_boot.vts" />'
         '<include src="s2r://panorama/scripts/dlv_chat.vts" /></scripts>')
_SETTINGS_HOOK = ('<scripts><include src="s2r://panorama/scripts/dlv_boot.vts" />'
                  '<include src="s2r://panorama/scripts/dlv_settings.vts" /></scripts>')
# The slider goes under Audio > Volume, after the game's own last one there
# (voice chat), and is the game's own kind of slider so that it looks like the
# rest. It is tied to no console variable: dlv_settings.vts moves it and
# reports it. The tooltip is the argument of an event, so it has no commas.
SLIDER_ID = "DlvChatVolume"
_SLIDER_AFTER = 'id="SoundVoiceVolume"'
_SLIDER = (
    '<PopupSettingsSettingsRow onmouseover="UIShowTextTooltipStyled( How loud typed chat is spoken in hero '
    'voices. Added by the Deadlock Voice Chat mod, SettingsMenuTooltip )" '
    'onmouseout="UIHideTextTooltip()">'
    f'<CitadelSettingsSlider class="suboption volumeSlider" id="{SLIDER_ID}" text="Chat Voices (Mod)" '
    'min="0.0" max="1.0" snap="0.01" percentage="true" textentry="true" />'
    '</PopupSettingsSettingsRow>'
)


def resource(text: str, kind: str) -> bytes:
    """`text` as a compiled Panorama resource: `kind` is "xml" (a layout) or "vts" (a script)."""
    raw = text.encode("utf-8")
    # Layouts carry a checksum of their text; scripts are the text alone.
    payload = raw if kind == "vts" else struct.pack("<IH", zlib.crc32(raw), 0) + raw
    version = 2 if kind == "vts" else 3
    # Resource header (version 12) with a single block, DATA, which follows it.
    return struct.pack("<IHHII4sII", 32 + len(payload), 12, version, 8, 1,
                       b"DATA", 12, len(payload)) + b"\0" * 4 + payload


def pack(files: dict[str, bytes], output: Path) -> None:
    """Write `files` ({path inside the archive: contents}) as a single-file VPK, version 1."""
    by_type: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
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


def game_layout(game_dir: Path, layout: str = _LAYOUT) -> str:
    """A layout (the chat panel's, unless another is named) as your copy of the game has it, decompiled to XML."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            [str(ensure_s2v()), "-i", str(game_dir / "pak01_dir.vpk"), "-o", tmp, "-d",
             "-f", layout + ".vxml_c", "-q"],
            check=True, stdout=subprocess.DEVNULL,
        )
        text = (Path(tmp) / (layout + ".xml")).read_text(encoding="utf-8")
    # The decompiler signs its output with a comment; the layout starts at <root>.
    return text[text.index("<root"):].replace("\r\n", "\n")


def hook_layout(layout: str) -> str:
    """`layout` with the add-on's scripts included, and nothing else changed."""
    if layout.count("<snippets>") != 1 or 'id="ChatMessages"' not in layout:
        raise SystemExit(
            "The game's chat layout is not what this add-on was written for (a game update?).\n"
            "Nothing was built. The layout has to be looked at before the add-on is used again."
        )
    hooked = layout.replace("<snippets>", _HOOK + "\n\t<snippets>")
    ElementTree.fromstring(hooked)  # still well formed
    return hooked


def hook_settings(layout: str) -> str:
    """The settings menu's `layout` with the chat-voices slider under Audio > Volume.

    Raises ValueError if the menu is not built the way this expects: the
    add-on is then made without the slider, and chat is spoken all the same.
    """
    row_end = "</PopupSettingsSettingsRow>"
    if (layout.count(_SLIDER_AFTER) != 1 or layout.count("<snippets>") != 1 or "<scripts" in layout
            or SLIDER_ID in layout):
        raise ValueError("the settings menu is not laid out as this add-on expects (a game update?)")
    after = layout.find(row_end, layout.index(_SLIDER_AFTER))
    if after < 0:
        raise ValueError("the settings menu's volume sliders are not in rows any more")
    after += len(row_end)
    line_start = layout.rfind("\n", 0, layout.index(_SLIDER_AFTER))
    indent = re.match(r"[ \t]*", layout[line_start + 1:]).group()[:-1]  # the slider's line, one level out
    hooked = layout[:after] + "\n" + indent + _SLIDER + layout[after:]
    hooked = hooked.replace("<snippets>", _SETTINGS_HOOK + "\n\t<snippets>")
    ElementTree.fromstring(hooked)  # still well formed
    return hooked


def volume() -> int:
    """How loud the game's chat is spoken, 0 to 100: what the settings slider or `--volume` last said."""
    try:
        return max(0, min(100, int((ADDON_DIR / "volume").read_text(encoding="utf-8").strip())))
    except (OSError, ValueError):
        return 100


def set_volume(value: int) -> int:
    """Remember `value` (held to 0-100) as the loudness, and return it."""
    value = max(0, min(100, int(value)))
    ADDON_DIR.mkdir(parents=True, exist_ok=True)
    (ADDON_DIR / "volume").write_text(f"{value}\n", encoding="utf-8")
    return value


def token() -> str:
    """The secret the add-on shows the local server, so nothing else can make it speak."""
    path = ADDON_DIR / "token"
    if not path.is_file():
        ADDON_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_urlsafe(16), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()


def game_build(game_dir: Path) -> str:
    match = re.search(r"ClientVersion=(\d+)", (game_dir / "steam.inf").read_text(errors="replace"))
    return match.group(1) if match else "unknown"


def build(game_dir: Path, port: int = PORT, debug: bool = True) -> Path:
    """Build data/addon/dlv_chat.vpk from the game's chat and settings layouts and addon/."""
    layout = game_layout(game_dir)
    # The loudness as it stands now: what the slider shows until the server has answered.
    boot = "var DlvBoot = " + json.dumps({"port": port, "token": token(), "debug": debug,
                                          "volume": volume()}) + ";"
    files = {
        _LAYOUT + ".vxml_c": resource(hook_layout(layout), "xml"),
        "panorama/scripts/dlv_boot.vts_c": resource(boot, "vts"),
    }
    scripts = {script.stem: script.read_text(encoding="utf-8")
               for script in sorted((_SOURCE / "panorama" / "scripts").glob("*.vts"))}
    try:
        files[_SETTINGS_LAYOUT + ".vxml_c"] = resource(hook_settings(game_layout(game_dir, _SETTINGS_LAYOUT)), "xml")
        slider = ""
    except (ValueError, OSError, subprocess.CalledProcessError) as problem:
        slider = str(problem)
        del scripts["dlv_settings"]
    for name, text in scripts.items():
        files[f"panorama/scripts/{name}.vts_c"] = resource(text, "vts")
    pack(files, VPK)
    (ADDON_DIR / "build.json").write_text(json.dumps({
        "game_build": game_build(game_dir),
        "layout_sha256": hashlib.sha256(layout.encode()).hexdigest(),
        "port": port, "debug": debug, "volume_slider": not slider, "files": sorted(files),
    }, indent=1) + "\n", encoding="utf-8")
    if slider:
        print(f"Built without the volume slider in the game's settings: {slider}.\n"
              f"Chat is spoken as before; set the loudness with `scripts/install.sh --volume N`.")
    return VPK


# What a modded gameinfo.gi has in its search paths that the game's own does
# not, and the line of the game's that each group goes in front of. The engine
# takes the first "Game" path as the place for settings and writes unless
# "Mod" and "Write" say otherwise, so the addons folder cannot simply be put
# first: the game then looks for its key bindings there and will not start.
_ADDED = {
    "citadel": ("Mod\t\t\t\t\tcitadel", "Write\t\t\t\tcitadel", f"Game\t\t\t\t{_SEARCH_PATH}"),
    "core": ("Mod\t\t\t\t\tcore", "Write\t\t\t\tcore"),
}


def _entry(line: str) -> tuple[str, str] | None:
    """("game", "citadel") for the search-path line `Game citadel`; None for anything else."""
    parts = line.split("//", 1)[0].replace('"', "").split()
    return (parts[0].lower(), parts[1].lower()) if len(parts) == 2 else None


def _search_paths(lines: list[str]) -> range:
    """The lines of gameinfo.gi inside its SearchPaths block."""
    for start, line in enumerate(lines):
        if line.split("//", 1)[0].strip() == "SearchPaths":
            end = next(n for n in range(start, len(lines)) if lines[n].split("//", 1)[0].strip() == "}")
            return range(start + 1, end)
    raise SystemExit("gameinfo.gi has no SearchPaths block: this is not the file it used to be.")


def with_addons_path(gameinfo: str) -> str | None:
    """gameinfo.gi with the addons folder in its search paths; None if it is there already."""
    lines = gameinfo.splitlines(keepends=True)
    block = _search_paths(lines)
    if any(_entry(lines[n]) == ("game", _SEARCH_PATH) for n in block):
        return None
    out, done = [], set()
    for n, line in enumerate(lines):
        entry = _entry(line) if n in block else None
        if entry and entry[0] == "game" and entry[1] in _ADDED and entry[1] not in done:
            done.add(entry[1])
            indent = line[: len(line) - len(line.lstrip())]
            ending = "\r\n" if line.endswith("\r\n") else "\n"
            out += [indent + added + ending for added in _ADDED[entry[1]]]
        out.append(line)
    if done != set(_ADDED):
        raise SystemExit("gameinfo.gi does not list the search paths it used to (Game citadel, Game core).\n"
                         "Nothing was changed.")
    return "".join(out)


def without_addons_path(gameinfo: str) -> str:
    """gameinfo.gi without the lines with_addons_path adds."""
    lines = gameinfo.splitlines(keepends=True)
    block = _search_paths(lines)
    added = {_entry(line) for group in _ADDED.values() for line in group}
    return "".join(line for n, line in enumerate(lines) if not (n in block and _entry(line) in added))


def game_is_running() -> bool:
    """True if a process on this machine is the game (Linux; elsewhere it is not checked).

    Goes by each process's own program name, so that a shell command which
    merely mentions the game does not count.
    """
    for cmdline in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            program = cmdline.read_bytes().split(b"\0", 1)[0].decode("utf-8", "replace")
        except OSError:
            continue
        if re.split(r"[\\/]", program)[-1].lower() in ("deadlock.exe", "deadlock", "project8.exe"):
            return True
    return False


def _record() -> dict:
    return json.loads(_RECORD.read_text(encoding="utf-8")) if _RECORD.is_file() else {}


def install(game_dir: Path) -> None:
    """Copy the VPK into the game's addons folder and make the game look there."""
    if game_is_running():
        raise SystemExit("Deadlock is running. Close it first: it reads these files only at start.")
    if not VPK.is_file():
        raise SystemExit("Nothing to install: run `dlv-addon build` first.")
    addons = game_dir / "addons"
    addons.mkdir(exist_ok=True)
    record = _record()
    # The game loads addons named pak01_dir.vpk to pak99_dir.vpk. Keep our slot
    # if we have one; otherwise take the first that is free.
    target = Path(record["vpk"]) if record.get("vpk") else None
    if target is None or target.parent != addons:
        taken = {p.name for p in addons.glob("pak*_dir.vpk")}
        target = next(addons / f"pak{n:02d}_dir.vpk" for n in range(1, 100) if f"pak{n:02d}_dir.vpk" not in taken)
    others = sorted(p.name for p in addons.glob("*.vpk") if p != target)
    shutil.copy2(VPK, target)

    gameinfo = game_dir / "gameinfo.gi"
    original = gameinfo.read_bytes()
    patched = with_addons_path(original.decode("utf-8"))
    added = record.get("added_search_path", False)
    if patched is not None:
        backup = ADDON_DIR / f"gameinfo.gi.before-{game_build(game_dir)}"
        if not backup.is_file():
            backup.write_bytes(original)
        gameinfo.write_bytes(patched.encode("utf-8"))
        added = True
    _RECORD.write_text(json.dumps({"vpk": str(target), "added_search_path": added,
                                   "game_build": game_build(game_dir)}, indent=1) + "\n", encoding="utf-8")
    print(f"Installed {target}")
    print("gameinfo.gi: " + ("addons folder added to the search paths (original kept in data/addon/)"
                             if patched is not None else "already looks in the addons folder"))
    if others:
        print(f"Other add-ons are installed ({', '.join(others)}). One that also replaces the chat "
              f"layout would conflict with this.")


def remove(game_dir: Path) -> None:
    """Take the VPK out, and the search path too if this put it there and nothing else needs it."""
    if game_is_running():
        raise SystemExit("Deadlock is running. Close it first.")
    record = _record()
    if not record.get("vpk"):
        print("Not installed.")
        return
    Path(record["vpk"]).unlink(missing_ok=True)
    print(f"Removed {record['vpk']}")
    addons = game_dir / "addons"
    if record.get("added_search_path") and not any(addons.glob("*.vpk")):
        gameinfo = game_dir / "gameinfo.gi"
        text = gameinfo.read_bytes().decode("utf-8")
        gameinfo.write_bytes(without_addons_path(text).encode("utf-8"))
        print("gameinfo.gi: addons folder taken out of the search paths")
        if not any(addons.iterdir()):
            addons.rmdir()
    _RECORD.unlink()


def status(game_dir: Path) -> None:
    built = ADDON_DIR / "build.json"
    current = game_build(game_dir)
    print(f"Game: build {current} at {game_dir}")
    if built.is_file():
        info = json.loads(built.read_text(encoding="utf-8"))
        stale = "" if info["game_build"] == current else "  <- the game has updated since: build again"
        print(f"Built: {VPK} for game build {info['game_build']}, port {info['port']}"
              f"{', debug' if info['debug'] else ''}"
              f"{', with the volume slider' if info.get('volume_slider') else ', no volume slider'}{stale}")
    else:
        print("Built: no")
    record = _record()
    installed = record.get("vpk") and Path(record["vpk"]).is_file()
    print(f"Installed: {record['vpk'] if installed else 'no'}")
    looks = with_addons_path((game_dir / "gameinfo.gi").read_bytes().decode("utf-8")) is None
    print(f"gameinfo.gi looks in the addons folder: {'yes' if looks else 'no'}"
          + ("  <- a game update reset it: install again" if installed and not looks else ""))


_WARNING = """\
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
            print(_WARNING)
            if not sys.stdin.isatty():
                raise SystemExit("\nNot installing without a yes: run this in a terminal, or pass --yes.")
            if input("\nInstall? [y/N] ").strip().lower() not in ("y", "yes"):
                raise SystemExit("Nothing installed.")
        install(game_dir)
    elif args.action == "remove":
        remove(game_dir)
    else:
        status(game_dir)

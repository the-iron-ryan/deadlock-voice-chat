"""Locating the Deadlock install and the project's local working directories."""

from __future__ import annotations

import os
import re
from pathlib import Path

DEADLOCK_APP_ID: str = "1422450"

PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]
DATA_DIR: Path = PROJECT_ROOT / "data"
MODELS_DIR: Path = PROJECT_ROOT / "models"
TOOLS_DIR: Path = PROJECT_ROOT / "tools"
LOGS_DIR: Path = DATA_DIR / "logs"
SCRIPTS_DIR: Path = PROJECT_ROOT / "scripts"
ENGINE_DIR: Path = TOOLS_DIR / "GPT-SoVITS"
ENGINE_VENV: Path = TOOLS_DIR / "gsv-venv"

PACKAGE_DIR: Path = Path(__file__).resolve().parent
CONFIG_DIR: Path = PACKAGE_DIR / "config"
IMAGES_DIR: Path = PACKAGE_DIR / "assets" / "images"
TEMPLATES_DIR: Path = PACKAGE_DIR / "assets" / "templates"

# Programs fetched for a system that lacks them (system.ensure_ffmpeg) are found
# by everything here, and by what it starts, as if they were installed.
if (TOOLS_DIR / "ffmpeg" / "bin").is_dir():
    os.environ["PATH"] = str(TOOLS_DIR / "ffmpeg" / "bin") + os.pathsep + os.environ.get("PATH", "")


def steam_roots() -> list[Path]:
    """Where Steam may be installed, likeliest first."""
    if os.name != "nt":
        return [Path(root).expanduser() for root in (
            "~/.local/share/Steam", "~/.steam/steam", "~/.var/app/com.valvesoftware.Steam/.local/share/Steam")]
    import winreg

    roots: list[Path] = []
    for hive, key, name in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
        try:
            with winreg.OpenKey(hive, key) as opened:
                roots.append(Path(winreg.QueryValueEx(opened, name)[0]))
        except OSError:
            pass
    return [*roots, Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam"]


def steam_filter_lists(kind: str = "profanity") -> list[Path]:
    """The lists of what Steam stars out in chat, which Deadlock's chat follows: a pattern on each line.

    Steam downloads them next to its own program (`resource/` on Windows,
    `ubuntu12_32/resource/` on Linux), one for each language it filters. Where
    it has not yet, the English one it was installed with is given, gzipped.
    `kind` is "profanity" for swears or "banned" for slurs.
    """
    for root in steam_roots():
        try:
            lists = sorted({*root.glob(f"resource/filter_{kind}_*_cached.txt"),
                            *root.glob(f"*/resource/filter_{kind}_*_cached.txt")})
            lists = lists or [path for path in [root / f"resource/filter_{kind}_english.txt.gz"] if path.is_file()]
        except OSError:
            continue
        if lists:
            return lists
    return []


def library_of(vdf: str, app_id: str = DEADLOCK_APP_ID) -> Path | None:
    """The Steam library that holds the app, from the text of libraryfolders.vdf."""
    # Each library block is `"path" "<dir>"` followed by an `"apps"` map.
    for block in re.split(r'(?="path"\s+")', vdf):
        path = re.match(r'"path"\s+"([^"]+)"', block)
        if path and re.search(rf'"{app_id}"\s+"', block):
            return Path(path.group(1).replace("\\\\", "\\"))  # Windows paths are written with doubled backslashes
    return None


def find_game_dir() -> Path:
    """Return `<library>/steamapps/common/Deadlock/game/citadel`.

    Reads Steam's libraryfolders.vdf and picks the library that lists the
    Deadlock app id, so it works when the game lives on a secondary drive.
    """
    for root in steam_roots():
        vdf = root / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            library = library_of(vdf.read_text(encoding="utf-8", errors="replace"))
            game = library / "steamapps/common/Deadlock/game/citadel" if library else None
            if game and game.is_dir():
                return game
    raise FileNotFoundError(
        "Could not find a Deadlock install via Steam's libraryfolders.vdf. "
        "Pass --game-dir pointing at .../Deadlock/game/citadel"
    )

"""Locating the Deadlock install and the project's local working directories."""

from __future__ import annotations

import re
from pathlib import Path

DEADLOCK_APP_ID = "1422450"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
MODELS_DIR = PROJECT_ROOT / "models"
TOOLS_DIR = PROJECT_ROOT / "tools"

_STEAM_ROOTS = (
    "~/.local/share/Steam",
    "~/.steam/steam",
    "~/.var/app/com.valvesoftware.Steam/.local/share/Steam",
)


def find_game_dir() -> Path:
    """Return `<library>/steamapps/common/Deadlock/game/citadel`.

    Reads Steam's libraryfolders.vdf and picks the library that lists the
    Deadlock app id, so it works when the game lives on a secondary drive.
    """
    for root in _STEAM_ROOTS:
        vdf = Path(root).expanduser() / "steamapps" / "libraryfolders.vdf"
        if not vdf.is_file():
            continue
        # Each library block is `"path" "<dir>"` followed by an `"apps"` map.
        blocks = re.split(r'(?="path"\s+")', vdf.read_text(encoding="utf-8", errors="replace"))
        for block in blocks:
            path = re.match(r'"path"\s+"([^"]+)"', block)
            if path and re.search(rf'"{DEADLOCK_APP_ID}"\s+"', block):
                game = Path(path.group(1)) / "steamapps/common/Deadlock/game/citadel"
                if game.is_dir():
                    return game
    raise FileNotFoundError(
        "Could not find a Deadlock install via Steam's libraryfolders.vdf. "
        "Pass --game-dir pointing at .../Deadlock/game/citadel"
    )

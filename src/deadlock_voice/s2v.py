"""Source 2 Viewer CLI: fetched on demand, used to decode `.vsnd_c` out of the VPKs."""

from __future__ import annotations

import platform
import subprocess
import zipfile
from pathlib import Path

from . import config
from .paths import TOOLS_DIR
from .system import WINDOWS, download

SETTINGS = config.load("release")["source2viewer"]
S2V_VERSION: str = SETTINGS["version"]
S2V_URL: str = SETTINGS["url"]
S2V_THREADS: int = SETTINGS["threads"]

S2V_DIR: Path = TOOLS_DIR / "s2v"
S2V_BIN: Path = S2V_DIR / ("Source2Viewer-CLI.exe" if WINDOWS else "Source2Viewer-CLI")

# What `platform.machine()` says -> what the release calls that processor.
ARCHITECTURES: dict[str, str] = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64", "arm64": "arm64"}


def ensure_s2v() -> Path:
    """Return the path to Source2Viewer-CLI, downloading the pinned release if it is absent."""
    if S2V_BIN.is_file():
        return S2V_BIN
    url = S2V_URL.format(version=S2V_VERSION, system="windows" if WINDOWS else "linux",
                         arch=ARCHITECTURES[platform.machine().lower()])
    print(f"Fetching Source2Viewer-CLI {S2V_VERSION} ...")
    archive = download(url, TOOLS_DIR / "s2v.zip", "Source2Viewer-CLI")
    S2V_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as packed:
        packed.extractall(S2V_DIR)
    archive.unlink()
    S2V_BIN.chmod(0o755)  # does nothing on Windows
    return S2V_BIN


def export_sounds(vpk: Path, path_filter: str, out_dir: Path) -> None:
    """Decompile every `.vsnd_c` under `path_filter` in `vpk` into `out_dir`.

    The output mirrors the layout of the VPK: `out_dir/<path_filter>/<name>.mp3`,
    or `.wav`, whichever the game stores.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            str(ensure_s2v()),
            "-i", str(vpk),
            "-o", str(out_dir),
            "-d",
            "-e", "vsnd_c",
            "-f", path_filter,
            "--threads", str(S2V_THREADS),
            "-q",
        ],
        check=True,
    )

"""Source 2 Viewer CLI: fetched on demand, used to decode `.vsnd_c` out of the VPKs."""

from __future__ import annotations

import io
import platform
import subprocess
import urllib.request
import zipfile
from pathlib import Path

from .paths import TOOLS_DIR
from .system import WINDOWS

S2V_VERSION = "21.2"
_S2V_DIR = TOOLS_DIR / "s2v"
_S2V_BIN = _S2V_DIR / ("Source2Viewer-CLI.exe" if WINDOWS else "Source2Viewer-CLI")


def ensure_s2v() -> Path:
    """Return the path to Source2Viewer-CLI, downloading the pinned release if absent."""
    if _S2V_BIN.is_file():
        return _S2V_BIN
    arch = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64", "arm64": "arm64"}[platform.machine().lower()]
    url = (
        "https://github.com/ValveResourceFormat/ValveResourceFormat/releases/"
        f"download/{S2V_VERSION}/cli-{'windows' if WINDOWS else 'linux'}-{arch}.zip"
    )
    print(f"Fetching Source2Viewer-CLI {S2V_VERSION} ...")
    with urllib.request.urlopen(url) as resp:
        archive = zipfile.ZipFile(io.BytesIO(resp.read()))
    _S2V_DIR.mkdir(parents=True, exist_ok=True)
    archive.extractall(_S2V_DIR)
    _S2V_BIN.chmod(0o755)  # does nothing on Windows
    return _S2V_BIN


def export_sounds(vpk: Path, path_filter: str, out_dir: Path, threads: int = 8) -> None:
    """Decompile every `.vsnd_c` under `path_filter` in `vpk` into `out_dir`.

    Output mirrors the VPK layout: `out_dir/<path_filter>/<name>.mp3` (or .wav,
    whichever the game stores).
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
            "--threads", str(threads),
            "-q",
        ],
        check=True,
    )

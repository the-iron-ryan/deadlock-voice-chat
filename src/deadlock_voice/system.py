"""What differs between Linux and Windows, in one place.

Everything else in the project asks here instead of looking at the system
itself: where a virtual environment keeps its Python, which programs are
running, how to start something in the background and stop it with all it
started, how to keep the machine awake, and where ffmpeg is.
"""

from __future__ import annotations

import contextlib
import ctypes
import hashlib
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psutil

from . import config
from .paths import TOOLS_DIR

WINDOWS: bool = os.name == "nt"

FFMPEG: dict[str, Any] = config.load("hardware")["ffmpeg"]
FFMPEG_URL: str = FFMPEG["url"].format(version=FFMPEG["version"])
FFMPEG_SHA256: str = FFMPEG["sha256"]
FFMPEG_PROGRAMS: tuple[str, ...] = ("ffmpeg", "ffplay")

DOWNLOAD_ATTEMPTS: int = 4


def venv_python(venv: Path) -> Path:
    """Give the Python of a virtual environment."""
    return venv / "Scripts" / "python.exe" if WINDOWS else venv / "bin" / "python"


def file_name(program: str) -> str:
    """Give `program`'s own name, lower case, whichever system's path it is written as."""
    return re.split(r"[\\/]", program)[-1].lower()


def running_programs() -> set[str]:
    """Give the file names of the programs running now, lower case.

    On Linux they go by the name each was started as, which is also how a
    Windows game under Proton shows its own; a shell command that merely
    mentions a program does not count.
    """
    names: set[str] = set()
    for process in psutil.process_iter(["name"] if WINDOWS else ["cmdline"]):
        if WINDOWS:
            names.add((process.info["name"] or "").lower())
        elif process.info["cmdline"]:
            names.add(file_name(process.info["cmdline"][0]))
    return names


def command_lines() -> Iterator[tuple[psutil.Process, list[str]]]:
    """Give every process whose command line may be read, with that command line."""
    for process in psutil.process_iter(["cmdline"]):
        if process.info["cmdline"]:
            yield process, process.info["cmdline"]


def own_group() -> dict[str, int | bool]:
    """Give the Popen arguments for a program that a Ctrl+C meant for this one should not reach."""
    return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}


def background() -> dict[str, int | bool]:
    """Give the Popen arguments for a program that outlives the terminal and shows no window."""
    if WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def stop_tree(process: subprocess.Popen | psutil.Process, grace: float = 20.0) -> None:
    """End `process` and everything it started.

    On Linux it is asked first and has `grace` seconds to finish what it is
    doing. Windows has no such request for a program without a window, so
    there it is ended at once, children included.
    """
    family: list[psutil.Process]
    try:
        top = psutil.Process(process.pid)
        family = [*top.children(recursive=True), top]
    except psutil.NoSuchProcess:
        family = []
    if not WINDOWS and family:
        with contextlib.suppress(psutil.Error, OSError):
            process.terminate()
        with contextlib.suppress(subprocess.TimeoutExpired, psutil.TimeoutExpired):
            process.wait(timeout=grace)
    for member in family:
        with contextlib.suppress(psutil.Error):
            member.kill()
    psutil.wait_procs(family, timeout=5)
    if isinstance(process, subprocess.Popen):
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=5)


@contextlib.contextmanager
def stay_awake(why: str) -> Iterator[bool]:
    """Keep the machine from going to sleep meanwhile.

    Parameters
    ----------
    why : str
        The reason shown to whoever asks the system what is keeping it awake.

    Yields
    ------
    bool
        Whether the machine could be kept awake.
    """
    if WINDOWS:
        continuous, system_required = 0x80000000, 0x00000001
        held = bool(ctypes.windll.kernel32.SetThreadExecutionState(continuous | system_required))
        try:
            yield held
        finally:
            ctypes.windll.kernel32.SetThreadExecutionState(continuous)
        return
    lock: subprocess.Popen | None = None
    if shutil.which("systemd-inhibit"):
        # The lid switch too: on a laptop, closing the lid suspends regardless of a sleep lock.
        lock = subprocess.Popen(
            ["systemd-inhibit", "--what=sleep:idle:handle-lid-switch", "--mode=block",
             "--who=Deadlock Voice Chat", f"--why={why}", "sleep", "infinity"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with contextlib.suppress(subprocess.TimeoutExpired):
            lock.wait(timeout=0.5)  # it ends at once if the lock is refused
    try:
        yield lock is not None and lock.poll() is None
    finally:
        if lock is not None:
            stop_tree(lock, grace=2)


def uv() -> str:
    """Find the `uv` program, which is the one running this if `uv run` started it.

    The Windows installer (launcher/setup.c) keeps its own in tools/uv, and
    the watcher that Windows starts at login is not started by uv at all.

    Raises
    ------
    SystemExit
        If there is no `uv` to be found.
    """
    own = TOOLS_DIR / "uv" / ("uv.exe" if WINDOWS else "uv")
    found = os.environ.get("UV") or shutil.which("uv") or (str(own) if own.is_file() else None)
    if not found:
        raise SystemExit("`uv` is needed: https://docs.astral.sh/uv/getting-started/installation/")
    return found


def download(url: str, target: Path, label: str = "") -> Path:
    """Fetch `url` to `target`, carrying on where an interrupted download stopped.

    Parameters
    ----------
    url : str
        What to fetch.
    target : Path
        Where it goes; what has arrived so far is kept beside it as `<name>.part`.
    label : str
        What to call it in the progress lines, the file's name by default.

    Returns
    -------
    Path
        `target`, once all of it is there.

    Raises
    ------
    SystemExit
        If it still cannot be fetched after several attempts.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    label = label or target.name
    for attempt in range(DOWNLOAD_ATTEMPTS):
        last = attempt == DOWNLOAD_ATTEMPTS - 1
        have = part.stat().st_size if part.is_file() else 0
        request = urllib.request.Request(url, headers={"User-Agent": "deadlock-voice-chat"})
        if have:
            request.add_header("Range", f"bytes={have}-")
        try:
            with urllib.request.urlopen(request, timeout=60) as reply:
                resumed = reply.status == 206
                total = int(reply.headers.get("Content-Length") or 0) + (have if resumed else 0)
                done, shown = have if resumed else 0, time.monotonic()
                with part.open("ab" if resumed else "wb") as out:
                    while block := reply.read(1 << 20):
                        out.write(block)
                        done += len(block)
                        if total > 50e6 and time.monotonic() - shown > 5:
                            shown = time.monotonic()
                            print(f"  {label}: {done / 1e6:.0f} of {total / 1e6:.0f} MB", flush=True)
            if total and done != total:
                raise OSError(f"got {done} of {total} bytes")
            part.replace(target)
            return target
        except urllib.error.HTTPError as error:
            if error.code == 416:  # the part is no beginning of this file: start over
                part.unlink(missing_ok=True)
            elif error.code < 500 or last:
                raise SystemExit(f"Could not download {url}: {error}") from None
        except OSError as error:
            if last:
                raise SystemExit(f"Could not download {url}: {error}") from None
        time.sleep(2 * (attempt + 1))
    raise SystemExit(f"Could not download {url}")


def missing_ffmpeg() -> list[str]:
    """Name the programs of ffmpeg that are not to be found on this PC."""
    return [name for name in FFMPEG_PROGRAMS if not shutil.which(name)]


def ensure_ffmpeg() -> None:
    """Have ffmpeg and ffplay, which on Windows are fetched into tools/ffmpeg if missing and elsewhere are asked for.

    Raises
    ------
    SystemExit
        If they are missing on Linux, or the download is not the file it should be.
    """
    missing = missing_ffmpeg()
    if not missing:
        return
    if not WINDOWS:
        raise SystemExit(f"{' and '.join(missing)} missing: install ffmpeg with your package manager "
                         "(apt install ffmpeg, dnf install ffmpeg, pacman -S ffmpeg) and run this again.")
    folder = TOOLS_DIR / "ffmpeg" / "bin"
    archive = download(FFMPEG_URL, TOOLS_DIR / "ffmpeg.zip", "ffmpeg")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != FFMPEG_SHA256:
        archive.unlink()
        raise SystemExit("The ffmpeg download is not the file it should be; it was thrown away. Try again.")
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as packed:
        for member in packed.namelist():
            if file_name(member) in {f"{name}.exe" for name in FFMPEG_PROGRAMS}:
                (folder / file_name(member)).write_bytes(packed.read(member))
    archive.unlink()
    os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
    still = missing_ffmpeg()
    if still:
        raise SystemExit(f"{' and '.join(still)} not found in {FFMPEG_URL}")

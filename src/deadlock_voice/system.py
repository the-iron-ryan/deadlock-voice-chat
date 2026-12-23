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
from pathlib import Path
from typing import Iterator

import psutil

from .paths import TOOLS_DIR

WINDOWS = os.name == "nt"

# Windows has no package manager to rely on, so ffmpeg is fetched there.
_FFMPEG_VERSION = "9.1"
_FFMPEG_URL = ("https://github.com/GyanD/codexffmpeg/releases/download/"
               f"{_FFMPEG_VERSION}/ffmpeg-{_FFMPEG_VERSION}-essentials_build.zip")
_FFMPEG_SHA256 = "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd"
_FFMPEG_PROGRAMS = ("ffmpeg", "ffplay")


def venv_python(venv: Path) -> Path:
    """The Python of a virtual environment."""
    return venv / "Scripts" / "python.exe" if WINDOWS else venv / "bin" / "python"


def file_name(program: str) -> str:
    """`program`'s own name, lower case, whichever system's path it is written as."""
    return re.split(r"[\\/]", program)[-1].lower()


def running_programs() -> set[str]:
    """The file names of the programs running now, lower case.

    On Linux by the name each was started as, which is also how a Windows game
    under Proton shows its own; a shell command that merely mentions a program
    does not count.
    """
    names = set()
    for process in psutil.process_iter(["name"] if WINDOWS else ["cmdline"]):
        if WINDOWS:
            names.add((process.info["name"] or "").lower())
        elif process.info["cmdline"]:
            names.add(file_name(process.info["cmdline"][0]))
    return names


def command_lines() -> Iterator[tuple[psutil.Process, list[str]]]:
    """Every process whose command line may be read, with that command line."""
    for process in psutil.process_iter(["cmdline"]):
        if process.info["cmdline"]:
            yield process, process.info["cmdline"]


def own_group() -> dict:
    """Popen arguments for a program that a Ctrl+C meant for this one should not reach."""
    return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}


def background() -> dict:
    """Popen arguments for a program that outlives the terminal and shows no window."""
    if WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def stop_tree(process: subprocess.Popen | psutil.Process, grace: float = 20.0) -> None:
    """End `process` and everything it started.

    On Linux it is asked first and has `grace` seconds to finish what it is
    doing. Windows has no such request for a program without a window, so
    there it is ended at once, children included.
    """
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
    """Keep the machine from going to sleep meanwhile. Yields whether that worked."""
    if WINDOWS:
        continuous, system_required = 0x80000000, 0x00000001
        held = bool(ctypes.windll.kernel32.SetThreadExecutionState(continuous | system_required))
        try:
            yield held
        finally:
            ctypes.windll.kernel32.SetThreadExecutionState(continuous)
        return
    lock = None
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
    """The `uv` program: the one running this, if `uv run` started it.

    The Windows installer (launcher/setup.c) keeps its own in tools/uv, and
    the watcher that Windows starts at login is not started by uv at all.
    """
    own = TOOLS_DIR / "uv" / ("uv.exe" if WINDOWS else "uv")
    found = os.environ.get("UV") or shutil.which("uv") or (str(own) if own.is_file() else None)
    if not found:
        raise SystemExit("`uv` is needed: https://docs.astral.sh/uv/getting-started/installation/")
    return found


def download(url: str, target: Path, label: str = "") -> Path:
    """Fetch `url` to `target`, carrying on where an interrupted download stopped."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    label = label or target.name
    for attempt in range(4):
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
            elif error.code < 500 or attempt == 3:
                raise SystemExit(f"Could not download {url}: {error}") from None
        except OSError as error:
            if attempt == 3:
                raise SystemExit(f"Could not download {url}: {error}") from None
        time.sleep(2 * (attempt + 1))
    raise SystemExit(f"Could not download {url}")


def ensure_ffmpeg() -> None:
    """Have ffmpeg and ffplay: on Windows fetched into tools/ffmpeg if missing, elsewhere asked for."""
    missing = [name for name in _FFMPEG_PROGRAMS if not shutil.which(name)]
    if not missing:
        return
    if not WINDOWS:
        raise SystemExit(f"{' and '.join(missing)} missing: install ffmpeg with your package manager "
                         "(apt install ffmpeg, dnf install ffmpeg, pacman -S ffmpeg) and run this again.")
    folder = TOOLS_DIR / "ffmpeg" / "bin"
    archive = download(_FFMPEG_URL, TOOLS_DIR / "ffmpeg.zip", "ffmpeg")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != _FFMPEG_SHA256:
        archive.unlink()
        raise SystemExit("The ffmpeg download is not the file it should be; it was thrown away. Try again.")
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as packed:
        for member in packed.namelist():
            if file_name(member) in {f"{name}.exe" for name in _FFMPEG_PROGRAMS}:
                (folder / file_name(member)).write_bytes(packed.read(member))
    archive.unlink()
    os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
    still = [name for name in _FFMPEG_PROGRAMS if not shutil.which(name)]
    if still:
        raise SystemExit(f"{' and '.join(still)} not found in {_FFMPEG_URL}")

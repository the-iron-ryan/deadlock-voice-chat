"""Build DeadlockVoiceChatSetup.exe, the Windows installer people download (launcher/setup.c).

    uv run --with ziglang python launcher/build.py [--version v1.2.0]

The Zig compiler, which comes as a Python package, builds Windows programs on
any system, so this is the same command on Linux, on Windows and on GitHub.
The program lands in launcher/build/, which is not kept in git: releases get
theirs from .github/workflows/release.yml.

--version is the release's tag. The program then fetches the code of that tag;
without it, the code of the master branch, for trying things out.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HERE: Path = Path(__file__).parent
OUT: Path = HERE / "build" / "DeadlockVoiceChatSetup.exe"
# The Windows libraries that setup.c calls into.
LIBRARIES: tuple[str, ...] = (
    "urlmon", "wininet", "bcrypt", "shell32", "ole32", "comctl32", "advapi32", "user32", "gdi32")


def main() -> None:
    """Compile the program and print where it is, how large, and which code it will fetch.

    Raises
    ------
    SystemExit
        If the compiler fails or is not there.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--version", help="the release's tag, such as v1.2.0 (default: a trial build of master)")
    args = parser.parse_args()
    version, ref = (args.version, f"refs/tags/{args.version}") if args.version else ("dev", "refs/heads/master")
    OUT.parent.mkdir(exist_ok=True)
    command = [sys.executable, "-m", "ziglang", "cc", "-target", "x86_64-windows-gnu", "-Os", "-s", "-municode",
               "-Wall", "-Wextra", "-Werror", "-Wl,--subsystem,windows",
               f'-DDLV_VERSION="{version}"', f'-DDLV_REF="{ref}"',
               "setup.c", "setup.rc", "-o", str(OUT), *(f"-l{name}" for name in LIBRARIES)]
    try:
        subprocess.run(command, cwd=HERE, check=True)
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"The build failed (code {error.returncode}). Was this run with `uv run --with ziglang`?")
    for left in OUT.parent.glob("*.pdb"):  # the compiler's by-product, of no use here
        left.unlink()
    print(f"{OUT.relative_to(HERE.parent)}  {OUT.stat().st_size // 1024} kB  ({version}, code from {ref})")


if __name__ == "__main__":
    main()

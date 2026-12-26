"""Make the installer's pictures from the artwork in docs/images (maintainers; needs Pillow).

    uv run --with pillow python scripts/render_logo.py

Run it again when the logo or the icon changes, and commit what it writes:

    src/deadlock_voice/assets/images/logo.rgba       the logo small enough for a terminal, in two sizes (logo.py)
    src/deadlock_voice/assets/images/logo.png        the logo for the installer's window, logo-small.png for the
                                       top of its other pages, and an @2x of each for screens
                                       that are scaled up
    src/deadlock_voice/assets/images/icon.png        the window's icon
    launcher/setup.ico                 the icon of DeadlockVoiceChatSetup.exe

The installer itself then needs no imaging library.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "deadlock_voice" / "assets" / "images"
LOGO = ROOT / "docs" / "images" / "logo.png"  # the dark card: its cream lettering needs the dark behind it
ICON = ROOT / "docs" / "images" / "icon-speaker.png"

# Characters across, for a terminal. A character cell holds two pixels, one above the other.
TERMINAL_WIDTHS = (112, 88)
WINDOW_WIDTH, SMALL_WIDTH = 760, 260


def shrunk(image: Image.Image, width: int, even: bool = False) -> Image.Image:
    """`image` at `width` pixels across. Colour is weighted by how solid it is, so edges get no dark fringe."""
    height = round(width * image.height / image.width)
    if even:
        height += height % 2
    return image.convert("RGBa").resize((width, height), Image.LANCZOS).convert("RGBA")


def main() -> None:
    logo, icon = Image.open(LOGO).convert("RGBA"), Image.open(ICON).convert("RGBA")
    packed = b"DLV1" + bytes([len(TERMINAL_WIDTHS)])
    for width in TERMINAL_WIDTHS:
        small = shrunk(logo, width, even=True)
        packed += struct.pack("<HH", *small.size) + small.tobytes()
    (PACKAGE / "logo.rgba").write_bytes(zlib.compress(packed, 9))
    window = (("logo.png", WINDOW_WIDTH), ("logo@2x.png", 2 * WINDOW_WIDTH),
              ("logo-small.png", SMALL_WIDTH), ("logo-small@2x.png", 2 * SMALL_WIDTH))
    for name, width in window:
        shrunk(logo, width).save(PACKAGE / name, optimize=True)
    shrunk(icon, 128).save(PACKAGE / "icon.png", optimize=True)
    (ROOT / "launcher").mkdir(exist_ok=True)
    icon.save(ROOT / "launcher" / "setup.ico", sizes=[(size, size) for size in (16, 24, 32, 48, 64, 128, 256)])
    for path in (PACKAGE / "logo.rgba", *(PACKAGE / name for name, _ in window), PACKAGE / "icon.png",
                 ROOT / "launcher" / "setup.ico"):
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size / 1000:.0f} kB")


if __name__ == "__main__":
    main()

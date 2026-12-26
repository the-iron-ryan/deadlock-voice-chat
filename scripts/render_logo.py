"""Make the installer's pictures from the artwork in docs/images (maintainers; needs Pillow).

    uv run --with pillow python scripts/render_logo.py

Run it again when the logo or the icon changes, and commit what it writes:

    src/deadlock_voice/assets/images/logo.rgba   the logo small enough for a terminal, in two sizes (logo.py)
    src/deadlock_voice/assets/images/logo.png    the logo for the installer's window, logo-small.png for the
                                                 top of its other pages, and an @2x of each for screens
                                                 that are scaled up
    src/deadlock_voice/assets/images/icon.png    the window's icon
    launcher/setup.ico                           the icon of DeadlockVoiceChatSetup.exe

The installer itself then needs no imaging library.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

from PIL import Image

from deadlock_voice.paths import IMAGES_DIR, PROJECT_ROOT

# The dark card: its cream lettering needs the dark behind it.
LOGO: Path = PROJECT_ROOT / "docs" / "images" / "logo.png"
ICON: Path = PROJECT_ROOT / "docs" / "images" / "icon-speaker.png"
LAUNCHER_ICON: Path = PROJECT_ROOT / "launcher" / "setup.ico"

# Characters across, for a terminal. A character cell holds two pixels, one above the other.
TERMINAL_WIDTHS: tuple[int, ...] = (112, 88)
WINDOW_WIDTH: int = 760
SMALL_WIDTH: int = 260
WINDOW_LOGOS: tuple[tuple[str, int], ...] = (
    ("logo.png", WINDOW_WIDTH), ("logo@2x.png", 2 * WINDOW_WIDTH),
    ("logo-small.png", SMALL_WIDTH), ("logo-small@2x.png", 2 * SMALL_WIDTH))
ICON_WIDTH: int = 128
LAUNCHER_ICON_WIDTHS: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)


def shrunk(image: Image.Image, width: int, even: bool = False) -> Image.Image:
    """Scale a picture to `width` pixels across, and to an even height if `even`.

    Colour is weighted by how solid it is, so edges get no dark fringe.
    """
    height = round(width * image.height / image.width)
    if even:
        height += height % 2
    return image.convert("RGBa").resize((width, height), Image.LANCZOS).convert("RGBA")


def packed_logo(logo: Image.Image) -> bytes:
    """Pack the logo in each terminal size into the one file that logo.py reads.

    The file is "DLV1", the number of sizes, and for each size its width and
    height as two little-endian 16-bit numbers followed by its RGBA bytes, all
    of it compressed with zlib.
    """
    packed = b"DLV1" + bytes([len(TERMINAL_WIDTHS)])
    for width in TERMINAL_WIDTHS:
        small = shrunk(logo, width, even=True)
        packed += struct.pack("<HH", *small.size) + small.tobytes()
    return zlib.compress(packed, 9)


def main() -> None:
    """Write every picture and print the size of each."""
    logo, icon = Image.open(LOGO).convert("RGBA"), Image.open(ICON).convert("RGBA")
    written = [IMAGES_DIR / "logo.rgba"]
    written[0].write_bytes(packed_logo(logo))
    for name, width in WINDOW_LOGOS:
        shrunk(logo, width).save(IMAGES_DIR / name, optimize=True)
        written.append(IMAGES_DIR / name)
    shrunk(icon, ICON_WIDTH).save(IMAGES_DIR / "icon.png", optimize=True)
    icon.save(LAUNCHER_ICON, sizes=[(size, size) for size in LAUNCHER_ICON_WIDTHS])
    for path in (*written, IMAGES_DIR / "icon.png", LAUNCHER_ICON):
        print(f"{path.relative_to(PROJECT_ROOT)}  {path.stat().st_size / 1000:.0f} kB")


if __name__ == "__main__":
    main()

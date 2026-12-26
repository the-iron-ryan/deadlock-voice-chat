"""Make the installer's pictures from the artwork in docs/images (maintainers; needs Pillow).

    uv run --with pillow python scripts/render_logo.py

Run it again when the logo changes, and commit what it writes:

    src/deadlock_voice/assets/images/logo.rgba   the logo small enough for a terminal, in two sizes (logo.py)
    src/deadlock_voice/assets/images/logo.png    the logo for the installer's window, logo-small.png for the
                                                 top of its other pages, and an @2x of each for screens
                                                 that are scaled up
    src/deadlock_voice/assets/images/icon.png    the window's icon: the logo's portrait on a dark tile
    launcher/setup.ico                           the icon of DeadlockVoiceChatSetup.exe

The installer itself then needs no imaging library.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

from PIL import Image, ImageDraw

from deadlock_voice.paths import IMAGES_DIR, PROJECT_ROOT

# The dark card: its cream lettering needs the dark behind it.
LOGO: Path = PROJECT_ROOT / "docs" / "images" / "logo.png"
# The same logo without its card, which the icon's portrait is cut from.
CLEAR_LOGO: Path = PROJECT_ROOT / "docs" / "images" / "logo-clear.png"
LAUNCHER_ICON: Path = PROJECT_ROOT / "launcher" / "setup.ico"

# Characters across, for a terminal. A character cell holds two pixels, one above the other.
TERMINAL_WIDTHS: tuple[int, ...] = (112, 88)
WINDOW_WIDTH: int = 760
SMALL_WIDTH: int = 260
WINDOW_LOGOS: tuple[tuple[str, int], ...] = (
    ("logo.png", WINDOW_WIDTH), ("logo@2x.png", 2 * WINDOW_WIDTH),
    ("logo-small.png", SMALL_WIDTH), ("logo-small@2x.png", 2 * SMALL_WIDTH))
ICON_WIDTH: int = 128
# The portrait starts this far across the logo and runs off its right and bottom edges.
PORTRAIT_LEFT: int = 1539
ICON_MARGIN: int = 33
ICON_CARD: tuple[int, int, int] = (51, 51, 51)
ICON_CORNER: float = 0.18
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


def portrait_icon(clear_logo: Image.Image) -> Image.Image:
    """Cut the logo's portrait out and set it on a square dark tile with round corners.

    The portrait keeps the logo's framing, with its shoulder running off the
    right and bottom edges of the tile as it does off the card.
    """
    side = clear_logo.width - PORTRAIT_LEFT + ICON_MARGIN
    portrait = clear_logo.crop((PORTRAIT_LEFT, 0, clear_logo.width, side))
    tile = Image.new("RGBA", (side, side), (*ICON_CARD, 255))
    tile.alpha_composite(portrait, (ICON_MARGIN, 0))
    # Drawn four times too large and scaled down, which smooths the corners.
    mask = Image.new("L", (4 * side, 4 * side), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, 4 * side - 1, 4 * side - 1), radius=round(4 * side * ICON_CORNER), fill=255)
    tile.putalpha(mask.resize((side, side), Image.LANCZOS))
    return tile


def main() -> None:
    """Write every picture and print the size of each."""
    logo = Image.open(LOGO).convert("RGBA")
    icon = portrait_icon(Image.open(CLEAR_LOGO).convert("RGBA"))
    written = [IMAGES_DIR / "logo.rgba"]
    written[0].write_bytes(packed_logo(logo))
    for name, width in WINDOW_LOGOS:
        shrunk(logo, width).save(IMAGES_DIR / name, optimize=True)
        written.append(IMAGES_DIR / name)
    shrunk(icon, ICON_WIDTH).save(IMAGES_DIR / "icon.png", optimize=True)
    shrunk(icon, max(LAUNCHER_ICON_WIDTHS)).save(LAUNCHER_ICON, sizes=[(size, size) for size in LAUNCHER_ICON_WIDTHS])
    for path in (*written, IMAGES_DIR / "icon.png", LAUNCHER_ICON):
        print(f"{path.relative_to(PROJECT_ROOT)}  {path.stat().st_size / 1000:.0f} kB")


if __name__ == "__main__":
    main()

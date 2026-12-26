"""The logo, drawn in a terminal with coloured half blocks: two pixels to a character cell.

The pixels are in logo.rgba, made from docs/images/logo.png by
scripts/render_logo.py in two sizes. A cell shows its upper pixel as the
colour of a "▀" and its lower one as the colour behind it; where the picture
is clear, the terminal's own background shows through.
"""

from __future__ import annotations

import functools
import struct
import zlib
from pathlib import Path

from rich.style import Style
from rich.text import Text

from .paths import IMAGES_DIR

LOGO_FILE: Path = IMAGES_DIR / "logo.rgba"
FILE_SIGNATURE: bytes = b"DLV1"
SOLID_ALPHA: int = 128  # a pixel less solid than this is left clear

Colour = tuple[int, int, int]
Picture = tuple[int, int, bytes]  # width, height and RGBA bytes


@functools.cache
def pictures() -> tuple[Picture, ...]:
    """The logo in each size the file holds, widest first.

    Raises
    ------
    ValueError
        If the file does not begin with the signature scripts/render_logo.py writes.
    """
    data = zlib.decompress(LOGO_FILE.read_bytes())
    if data[:4] != FILE_SIGNATURE:
        raise ValueError(f"{LOGO_FILE.name} is not a logo file")
    found: list[Picture] = []
    at = 5
    for _ in range(data[4]):
        width, height = struct.unpack_from("<HH", data, at)
        found.append((width, height, data[at + 4:at + 4 + width * height * 4]))
        at += 4 + width * height * 4
    return tuple(sorted(found, reverse=True))


def sizes() -> list[tuple[int, int]]:
    """The columns and lines of each size there is, widest first."""
    return [(width, height // 2) for width, height, _ in pictures()]


def hex_colour(colour: Colour) -> str:
    """A colour as rich takes it: "#rrggbb"."""
    return "#%02x%02x%02x" % colour


@functools.cache
def render(width: int, height: int, pixels: bytes) -> Text:
    """One picture as text: a half block in each cell, coloured by the two pixels it stands for."""
    def pixel(x: int, y: int) -> Colour | None:
        at = (y * width + x) * 4
        return (pixels[at], pixels[at + 1], pixels[at + 2]) if pixels[at + 3] >= SOLID_ALPHA else None

    styles: dict[tuple[Colour, Colour | None], Style] = {}
    text = Text(no_wrap=True, end="")
    for y in range(0, height, 2):
        for x in range(width):
            upper, lower = pixel(x, y), pixel(x, y + 1)
            if upper is None and lower is None:
                text.append(" ")
                continue
            # With one of the two clear, the block that covers only the other half is drawn.
            block, front, behind = ("▀", upper, lower) if upper is not None else ("▄", lower, None)
            if (front, behind) not in styles:
                styles[front, behind] = Style(color=hex_colour(front), bgcolor=hex_colour(behind) if behind else None)
            text.append(block, styles[front, behind])
        if y + 2 < height:
            text.append("\n")
    return text


def drawn(columns: int, lines: int) -> Text | None:
    """The largest logo that fits in `columns` by `lines` characters; None if not even the small one does."""
    for width, height, pixels in pictures():
        if width <= columns and height // 2 <= lines:
            return render(width, height, pixels)
    return None

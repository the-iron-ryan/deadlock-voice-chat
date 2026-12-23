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

_FILE = Path(__file__).with_name("logo.rgba")
_SOLID = 128  # a pixel less solid than this is left clear


@functools.cache
def _pictures() -> tuple[tuple[int, int, bytes], ...]:
    """(width, height, RGBA bytes) of each size, widest first."""
    data = zlib.decompress(_FILE.read_bytes())
    if data[:4] != b"DLV1":
        raise ValueError(f"{_FILE.name} is not a logo file")
    pictures, at = [], 5
    for _ in range(data[4]):
        width, height = struct.unpack_from("<HH", data, at)
        pictures.append((width, height, data[at + 4:at + 4 + width * height * 4]))
        at += 4 + width * height * 4
    return tuple(sorted(pictures, reverse=True))


def sizes() -> list[tuple[int, int]]:
    """(columns, lines) of each size there is, widest first."""
    return [(width, height // 2) for width, height, _ in _pictures()]


@functools.cache
def _drawn(width: int, height: int, pixels: bytes) -> Text:
    def pixel(x: int, y: int) -> tuple[int, int, int] | None:
        at = (y * width + x) * 4
        return (pixels[at], pixels[at + 1], pixels[at + 2]) if pixels[at + 3] >= _SOLID else None

    styles: dict = {}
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
                styles[front, behind] = Style(color="#%02x%02x%02x" % front,
                                              bgcolor="#%02x%02x%02x" % behind if behind else None)
            text.append(block, styles[front, behind])
        if y + 2 < height:
            text.append("\n")
    return text


def drawn(columns: int, lines: int) -> Text | None:
    """The largest logo that fits in `columns` by `lines` characters; None if not even the small one does."""
    for width, height, pixels in _pictures():
        if width <= columns and height // 2 <= lines:
            return _drawn(width, height, pixels)
    return None

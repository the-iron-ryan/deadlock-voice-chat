"""Small helpers for the 16-bit sound the mod passes around as wav bytes."""

from __future__ import annotations

import io
import wave
from array import array
from dataclasses import dataclass


@dataclass
class Wav:
    """A decoded wav: its sample rate, channel count, sample width in bytes, samples, and length in frames."""

    rate: int
    channels: int
    width: int
    samples: array
    frames: int  # as the header gives it, which is more than `samples` holds if the wav was cut short

    @property
    def seconds(self) -> float:
        """How long the sound lasts."""
        return self.frames / self.rate

    @property
    def is_plain(self) -> bool:
        """Whether this is 16-bit mono, the only form most of the mod works on."""
        return self.width == 2 and self.channels == 1


def read_wav(wav: bytes) -> Wav:
    """Decode wav bytes; the samples are signed 16-bit when the width is two bytes, and bare bytes otherwise."""
    with wave.open(io.BytesIO(wav), "rb") as opened:
        frames = opened.readframes(opened.getnframes())
        width = opened.getsampwidth()
        return Wav(opened.getframerate(), opened.getnchannels(), width,
                   array("h" if width == 2 else "b", frames), opened.getnframes())


def write_wav(samples: array | bytes, rate: int, channels: int = 1, width: int = 2) -> bytes:
    """Encode samples (an array or raw little-endian bytes) as wav bytes, 16-bit unless `width` says otherwise."""
    out = io.BytesIO()
    with wave.open(out, "wb") as opened:
        opened.setnchannels(channels)
        opened.setsampwidth(width)
        opened.setframerate(rate)
        opened.writeframes(samples if isinstance(samples, bytes) else samples.tobytes())
    return out.getvalue()


def peak(samples: array) -> int:
    """The largest absolute sample value, or zero for silence."""
    return max(max(samples, default=0), -min(samples, default=0))

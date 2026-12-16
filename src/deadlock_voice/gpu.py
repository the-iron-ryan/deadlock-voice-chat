"""The graphics card: whose it is, which PyTorch it needs, and how full it is.

NVIDIA cards are asked through NVML, which comes with their driver on Linux
and Windows alike. AMD cards are read from the Linux driver's files in /sys.
"""

from __future__ import annotations

import functools
import json
from dataclasses import dataclass
from pathlib import Path

from .paths import TOOLS_DIR

# Which make of card the engine in tools/gsv-venv was installed for (engine.py writes it).
_INSTALLED_FOR = TOOLS_DIR / "gsv-venv" / "engine.json"

_INDEX = "https://download.pytorch.org/whl/"
# NVIDIA's RTX 50 series (compute capability 12) came after CUDA 12.6, and the
# builds for 12.8 leave out the oldest cards that 12.6 still serves.
_NEWEST_FOR_CU126 = 11


@dataclass(frozen=True)
class Card:
    make: str  # "nvidia" or "amd"
    name: str
    total: int  # bytes
    used: int
    index: int = 0  # NVIDIA: its number, in the order the cards sit in the machine
    capability: int = 0  # NVIDIA: the major compute capability (8 and 9: RTX 30 and 40, 12: RTX 50)


@functools.cache
def _nvml():
    """The NVML module, started; None on a machine without NVIDIA's driver."""
    try:
        import pynvml
        pynvml.nvmlInit()
        return pynvml
    except Exception:  # no driver, or one too old to ask: the same thing here
        return None


def _nvidia_card(index: int) -> Card:
    nvml = _nvml()
    handle = nvml.nvmlDeviceGetHandleByIndex(index)
    memory = nvml.nvmlDeviceGetMemoryInfo(handle)
    name = nvml.nvmlDeviceGetName(handle)
    try:
        capability = nvml.nvmlDeviceGetCudaComputeCapability(handle)[0]
    except nvml.NVMLError:
        capability = 0
    return Card("nvidia", name.decode() if isinstance(name, bytes) else name,
                memory.total, memory.used, index, capability)


def nvidia_cards() -> list[Card]:
    nvml = _nvml()
    if nvml is None:
        return []
    try:
        return [_nvidia_card(index) for index in range(nvml.nvmlDeviceGetCount())]
    except nvml.NVMLError:
        return []


def amd_cards(root: Path = Path("/sys/class/drm")) -> list[Card]:
    """AMD cards as the Linux driver lists them; none on other systems."""
    cards = []
    for total in sorted(root.glob("card*/device/mem_info_vram_total")):
        try:
            cards.append(Card("amd", "AMD graphics card", int(total.read_text(encoding="ascii")),
                              int(total.with_name("mem_info_vram_used").read_text(encoding="ascii"))))
        except (OSError, ValueError):
            pass
    return cards


def largest(cards: list[Card]) -> Card | None:
    """The card with the most memory: a laptop's built-in graphics never wins over a real card."""
    return max(cards, key=lambda card: card.total, default=None)


def installed_for() -> str:
    """The make of card the engine was installed for: "nvidia", "amd" or "cpu"."""
    try:
        return json.loads(_INSTALLED_FOR.read_text(encoding="utf-8"))["gpu"]
    except (OSError, ValueError, KeyError):
        return "amd"  # installed before this was written down, when there was no other


def remember(make: str) -> None:
    _INSTALLED_FOR.write_text(json.dumps({"gpu": make}) + "\n", encoding="utf-8")


def in_use() -> Card | None:
    """The card the voices run on, as full as it is now; None if it cannot be asked."""
    make = installed_for()
    return largest(nvidia_cards() if make == "nvidia" else amd_cards() if make == "amd" else [])


def device() -> str:
    """What PyTorch calls it. An AMD card answers to "cuda" as well."""
    return "cpu" if installed_for() == "cpu" else "cuda"


def environment() -> dict[str, str]:
    """Which card PyTorch should use, as environment variables."""
    card = in_use() if installed_for() == "nvidia" else None
    # PyTorch numbers NVIDIA cards fastest first unless told to count as NVML does.
    return {"CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_VISIBLE_DEVICES": str(card.index if card else 0)}


def torch_index(make: str, card: Card | None = None) -> str:
    """Where the PyTorch build for this make of card comes from."""
    if make == "nvidia":
        return _INDEX + ("cu128" if card and card.capability > _NEWEST_FOR_CU126 else "cu126")
    return _INDEX + {"amd": "rocm6.4", "cpu": "cpu"}[make]

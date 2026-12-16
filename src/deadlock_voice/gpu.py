"""The graphics card: whose it is, which PyTorch it needs, and how full it is.

NVIDIA cards are asked through NVML, which comes with their driver on Linux
and Windows alike. AMD cards are read from the driver's files in /sys on Linux,
and on Windows through `clinfo`, a program that comes with AMD's driver.
"""

from __future__ import annotations

import functools
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .paths import TOOLS_DIR

# Which make of card the engine in tools/gsv-venv was installed for (engine.py writes it).
_INSTALLED_FOR = TOOLS_DIR / "gsv-venv" / "engine.json"

# The newest PyTorch that has a finished build for every system and make of
# card: 2.16 has none for AMD on Windows. torchaudio has its own numbers now.
TORCH, TORCHAUDIO = "2.15.0", "2.11.1"
_INDEX = "https://download.pytorch.org/whl/"
# AMD's own builds, the same for Linux and Windows. PyTorch's are for Linux only.
_AMD_INDEX, _ROCM = "https://stable.repo.amd.com/rocm/whl-next/", "rocm10.2.0"
_CUDA = "cu132"
# The first generation this CUDA still serves: GTX 16 and RTX 20. PyTorch 2.14
# was the last with a build for the GTX 10 series.
OLDEST_NVIDIA = (7, 5)
# A driver runs programs made for any CUDA 13 if it knows CUDA 13.0 itself.
CUDA_OF_DRIVER, NVIDIA_DRIVER = 13, "580"


@dataclass(frozen=True)
class Card:
    make: str  # "nvidia" or "amd"
    name: str
    total: int  # bytes
    used: int | None  # None where the driver does not say
    index: int = 0  # NVIDIA: its number, in the order the cards sit in the machine
    capability: tuple[int, int] = (0, 0)  # NVIDIA: what generation it is, as CUDA counts them
    chip: str = ""  # AMD: what ROCm calls it, such as gfx1100 (RX 7900)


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
        capability = tuple(nvml.nvmlDeviceGetCudaComputeCapability(handle))
    except nvml.NVMLError:
        capability = (0, 0)
    return Card("nvidia", name.decode() if isinstance(name, bytes) else name,
                memory.total, memory.used, index, capability)


def nvidia_driver_is_old() -> bool:
    """True if NVIDIA's driver says it is too old for this CUDA. PyTorch would then not see the card at all."""
    nvml = _nvml()
    if nvml is None:
        return False
    try:
        return nvml.nvmlSystemGetCudaDriverVersion_v2() // 1000 < CUDA_OF_DRIVER
    except nvml.NVMLError:
        return False


def nvidia_cards() -> list[Card]:
    nvml = _nvml()
    if nvml is None:
        return []
    try:
        return [_nvidia_card(index) for index in range(nvml.nvmlDeviceGetCount())]
    except nvml.NVMLError:
        return []


def _read_clinfo(text: str) -> list[Card]:
    """The AMD cards in what `clinfo` prints: a block of "name: value" lines for each device."""
    cards = []
    for block in re.split(r"(?m)^\s*Device Type:", text)[1:]:
        found = {}
        for line in block.splitlines()[1:]:
            name, colon, value = line.partition(":")
            if colon:
                found.setdefault(name.strip().lower(), value.strip())
        chip = re.match(r"gfx[0-9a-f]+", found.get("name", ""))
        total = found.get("global memory size", "")
        if "GPU" in block.splitlines()[0] and chip and total.isdigit():
            cards.append(Card("amd", found.get("board name") or "AMD graphics card", int(total), None, chip=chip.group()))
    return cards


@functools.cache  # it takes a second, and cards do not come and go
def _clinfo_cards() -> tuple[Card, ...]:
    program = shutil.which("clinfo")
    if program is None:
        return ()
    try:
        text = subprocess.run([program], capture_output=True, encoding="utf-8", errors="replace", timeout=30,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ()
    return tuple(_read_clinfo(text))


def _amd_chips(nodes: Path) -> dict[str, str]:
    """ROCm's name for each AMD card the Linux driver lets compute, by its render device ("renderD128")."""
    chips = {}
    for file in nodes.glob("*/properties"):
        try:
            found = dict(line.split() for line in file.read_text(encoding="ascii").splitlines())
            version = int(found["gfx_target_version"])  # 110003 is gfx1103, 90010 is gfx90a
        except (OSError, ValueError, KeyError):
            continue
        if version:
            chips[f"renderD{found.get('drm_render_minor')}"] = (
                f"gfx{version // 10000}{version // 100 % 100}{version % 100:x}")
    return chips


def amd_cards(root: Path = Path("/sys/class/drm"), nodes: Path = Path("/sys/class/kfd/kfd/topology/nodes")) -> list[Card]:
    """AMD cards: as the Linux driver lists them, or as `clinfo` does on Windows."""
    if os.name == "nt":
        return list(_clinfo_cards())
    cards, chips = [], _amd_chips(nodes)
    for total in sorted(root.glob("card*/device/mem_info_vram_total")):
        try:
            render = next((path.name for path in total.parent.glob("drm/renderD*")), "")
            cards.append(Card("amd", "AMD graphics card", int(total.read_text(encoding="ascii")),
                              int(total.with_name("mem_info_vram_used").read_text(encoding="ascii")),
                              chip=chips.get(render, "")))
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
    _INSTALLED_FOR.write_text(json.dumps({"gpu": make, "torch": TORCH}) + "\n", encoding="utf-8")


def torch_is_current() -> bool:
    """True if the engine has the PyTorch named above: an update of this project may bring another."""
    try:
        return json.loads(_INSTALLED_FOR.read_text(encoding="utf-8")).get("torch") == TORCH
    except (OSError, ValueError):
        return False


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


def torch_packages(make: str, card: Card | None = None) -> tuple[list[str], str]:
    """(what to install, the index it comes from): PyTorch for this make of card.

    The build is named in full, or a PyTorch for another make would count as
    installed already. AMD's comes in parts, one for each chip.
    """
    build = {"nvidia": _CUDA, "amd": _ROCM, "cpu": "cpu"}[make]
    parts = f"[device-{card.chip if card and card.chip else 'all'}]" if make == "amd" else ""
    return ([f"torch{parts}=={TORCH}+{build}", f"torchaudio=={TORCHAUDIO}+{build}"],
            _AMD_INDEX if make == "amd" else _INDEX + build)

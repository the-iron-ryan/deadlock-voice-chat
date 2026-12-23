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
    index: int = 0  # its number: NVIDIA's in the order the cards sit in the machine, AMD's as ROCm counts them
    capability: tuple[int, int] = (0, 0)  # NVIDIA: what generation it is, as CUDA counts them
    chip: str = ""  # AMD: what ROCm calls it, such as gfx1100 (RX 7900)
    unique: str = ""  # AMD on Linux: the card's own number as ROCm takes it ("GPU-0a3e855c00000000"), if it has one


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


def _amd_nodes(nodes: Path) -> dict[str, tuple[str, int, str]]:
    """What ROCm goes by for each AMD card the Linux driver lets compute, by its render device ("renderD128"):
    its name for the chip, the card's place in ROCm's own count, and the card's own number ("" if it has none)."""
    found_nodes: dict[str, tuple[str, int, str]] = {}
    for file in sorted(nodes.glob("*/properties"), key=lambda file: (len(file.parent.name), file.parent.name)):
        try:
            found = dict(line.split() for line in file.read_text(encoding="ascii").splitlines())
            version = int(found["gfx_target_version"])  # 110003 is gfx1103, 90010 is gfx90a
            unique = int(found.get("unique_id", 0))
        except (OSError, ValueError, KeyError):
            continue
        if version:
            found_nodes[f"renderD{found.get('drm_render_minor')}"] = (
                f"gfx{version // 10000}{version // 100 % 100}{version % 100:x}", len(found_nodes),
                f"GPU-{unique:016x}" if unique else "")
    return found_nodes


def _amd_name(device: Path, names: Path) -> str:
    """What the card is sold as, from the list that comes with the Linux graphics libraries (libdrm)."""
    try:
        model, revision = (int((device / file).read_text(encoding="ascii"), 16) for file in ("device", "revision"))
        for line in names.read_text(encoding="utf-8", errors="replace").splitlines():
            entry = [part.strip() for part in line.split(",")]
            if len(entry) == 3 and not line.startswith("#") and (int(entry[0], 16), int(entry[1], 16)) == (model, revision):
                return entry[2]
    except (OSError, ValueError):
        pass
    return "AMD graphics card"


def amd_cards() -> list[Card]:
    """AMD cards: as the Linux driver lists them, or as `clinfo` does on Windows."""
    return list(_clinfo_cards()) if os.name == "nt" else linux_amd_cards()


def linux_amd_cards(root: Path = Path("/sys/class/drm"), nodes: Path = Path("/sys/class/kfd/kfd/topology/nodes"),
                    names: Path = Path("/usr/share/libdrm/amdgpu.ids")) -> list[Card]:
    """AMD cards as the Linux driver's files list them."""
    cards, known = [], _amd_nodes(nodes)
    for total in sorted(root.glob("card*/device/mem_info_vram_total")):
        try:
            render = next((path.name for path in total.parent.glob("drm/renderD*")), "")
            chip, index, unique = known.get(render, ("", 0, ""))
            cards.append(Card("amd", _amd_name(total.parent, names), int(total.read_text(encoding="ascii")),
                              int(total.with_name("mem_info_vram_used").read_text(encoding="ascii")),
                              index=index, chip=chip, unique=unique))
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


# How many voices to keep on the graphics card, by how much memory the card has:
# (from this many GiB, voices). The limits sit half a GiB under 12 and 20,
# because a card reports a little less than the size on its box.
VOICE_TIERS = ((0.0, 1), (11.5, 6), (19.5, 12))


def recommended_voices(card_bytes: int) -> int:
    """How many voices to keep loaded on a card with this much memory."""
    return max(voices for limit, voices in VOICE_TIERS if card_bytes >= limit * 2**30)


def suited_voices() -> int:
    """How many voices suit the card that is in use now; a full match's twelve if it cannot be asked.

    Asked each time the voices start, so that a PC used with two cards in turn
    (a laptop's own, and a larger one at home) gets each card's number.
    """
    card = in_use()
    return recommended_voices(card.total) if card and card.total else 12


def device() -> str:
    """What PyTorch calls it. An AMD card answers to "cuda" as well."""
    return "cpu" if installed_for() == "cpu" else "cuda"


def environment() -> dict[str, str]:
    """Which card PyTorch should use, as environment variables."""
    make = installed_for()
    card = in_use() if make in ("nvidia", "amd") else None
    # PyTorch numbers NVIDIA cards fastest first unless told to count as NVML does.
    chosen = {"CUDA_DEVICE_ORDER": "PCI_BUS_ID",
              "CUDA_VISIBLE_DEVICES": str(card.index if card and make == "nvidia" else 0)}
    if make == "amd" and card and card.chip and os.name != "nt":
        # ROCm is shown this one card and no other, named by its own number where it has one. A laptop
        # has built-in graphics besides its real card, and PyTorch takes those for the larger of the two,
        # since they share the PC's memory.
        chosen["ROCR_VISIBLE_DEVICES"] = card.unique or str(card.index)
    return chosen


def installed_chips(venv: Path | None = None) -> set[str]:
    """The AMD chips the engine has its parts for, such as {"gfx1100"}: read from what is installed."""
    venv = venv or _INSTALLED_FOR.parent
    folders = [*venv.glob("lib/python*/site-packages"), venv / "Lib" / "site-packages"]
    return {named.group(1) for folder in folders for found in folder.glob("amd_torch_device_gfx*.dist-info")
            if (named := re.match(r"amd_torch_device_(gfx[0-9a-f]+)-", found.name))}


def missing_chip() -> str:
    """The chip of the AMD card that is here, if the engine has no part for it; "" if nothing is missing.

    AMD's PyTorch comes with the part for one chip. Another card than the one it
    was installed with (a laptop's own card, away from the big one at home) then
    fails on its first sum, with "invalid kernel file".
    """
    if installed_for() != "amd":
        return ""
    card, have = in_use(), installed_chips()
    return card.chip if card and card.chip and have and card.chip not in have else ""


def torch_packages(make: str, card: Card | None = None, have: set[str] | frozenset[str] = frozenset()
                   ) -> tuple[list[str], str]:
    """(what to install, the index it comes from): PyTorch for this make of card.

    The build is named in full, or a PyTorch for another make would count as
    installed already. AMD's comes in parts, one for each chip: the card's own,
    and those in `have`, which were installed for another card and stay.
    """
    build = {"nvidia": _CUDA, "amd": _ROCM, "cpu": "cpu"}[make]
    chips = sorted({*have, card.chip}) if card and card.chip else ["all"]
    parts = f"[{','.join(f'device-{chip}' for chip in chips)}]" if make == "amd" else ""
    return ([f"torch{parts}=={TORCH}+{build}", f"torchaudio=={TORCHAUDIO}+{build}"],
            _AMD_INDEX if make == "amd" else _INDEX + build)

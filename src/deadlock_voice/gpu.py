"""The graphics card: whose it is, which PyTorch it needs, and how full it is.

NVIDIA cards are asked through NVML, which comes with their driver on Linux
and Windows alike. AMD cards are read from the driver's files in /sys on Linux,
and on Windows through `clinfo`, a program that comes with AMD's driver.
"""

from __future__ import annotations

import functools
import re
import shutil
import subprocess
from collections.abc import Set
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Literal, NamedTuple

from . import config
from .files import read_json, write_json
from .paths import ENGINE_VENV
from .system import WINDOWS

Make = Literal["nvidia", "amd", "cpu"]
"""What the engine is installed for: a make of graphics card, or the processor alone."""

SETTINGS: dict[str, Any] = config.load("hardware")

TORCH: str = SETTINGS["torch"]["version"]
TORCHAUDIO: str = SETTINGS["torch"]["torchaudio_version"]
TORCH_INDEX: str = SETTINGS["torch"]["index_url"]
AMD_TORCH_INDEX: str = SETTINGS["torch"]["amd_index_url"]
CUDA_BUILD: str = SETTINGS["torch"]["cuda_build"]
ROCM_BUILD: str = SETTINGS["torch"]["rocm_build"]

OLDEST_NVIDIA: tuple[int, int] = tuple(SETTINGS["nvidia"]["oldest_capability"])
CUDA_OF_DRIVER: int = SETTINGS["nvidia"]["driver_cuda_major"]
NVIDIA_DRIVER: str = SETTINGS["nvidia"]["oldest_driver"]

# (from this many GiB of card memory, voices to keep loaded), smallest card first.
VOICE_TIERS: tuple[tuple[float, int], ...] = tuple(
    (float(tier["from_gib"]), int(tier["voices"])) for tier in SETTINGS["voices"]["tiers"])
VOICES_WHEN_CARD_UNKNOWN: int = SETTINGS["voices"]["when_card_unknown"]

# What the engine was installed for (engine.py has it written): {"gpu": make, "torch": version}.
ENGINE_RECORD: Path = ENGINE_VENV / "engine.json"

UNNAMED_AMD_CARD: str = "AMD graphics card"


@dataclass(frozen=True)
class Card:
    """A graphics card and how full its memory is.

    Attributes
    ----------
    make
        Whose card it is.
    name
        What the card is sold as.
    total
        Its memory, in bytes.
    used
        The memory in use, in bytes; None where the driver does not say.
    index
        Its number: NVIDIA's in the order the cards sit in the machine, AMD's
        as ROCm counts them.
    capability
        NVIDIA only: which generation it is, as CUDA counts them.
    chip
        AMD only: what ROCm calls it, such as gfx1100 for an RX 7900.
    unique
        AMD on Linux only: the card's own number as ROCm takes it
        ("GPU-0a3e855c00000000"), if it has one.
    """

    make: Literal["nvidia", "amd"]
    name: str
    total: int
    used: int | None
    index: int = 0
    capability: tuple[int, int] = (0, 0)
    chip: str = ""
    unique: str = ""


class AmdNode(NamedTuple):
    """What ROCm goes by for one AMD card that the Linux driver lets compute."""

    chip: str  # ROCm's name for the chip, such as gfx1103
    index: int  # the card's place in ROCm's own count
    unique: str  # the card's own number ("GPU-0a3e855c00000000"), or "" if it has none


@functools.cache
def load_nvml() -> ModuleType | None:
    """Give the NVML module, started, or None on a machine without NVIDIA's driver."""
    try:
        import pynvml
        pynvml.nvmlInit()
        return pynvml
    except Exception:  # no driver, or one too old to ask: the same thing here
        return None


def nvidia_card(index: int) -> Card:
    """Ask NVML about the NVIDIA card with this number."""
    nvml = load_nvml()
    handle = nvml.nvmlDeviceGetHandleByIndex(index)
    memory = nvml.nvmlDeviceGetMemoryInfo(handle)
    name = nvml.nvmlDeviceGetName(handle)
    try:
        major, minor = nvml.nvmlDeviceGetCudaComputeCapability(handle)
    except nvml.NVMLError:
        major, minor = 0, 0
    return Card("nvidia", name.decode() if isinstance(name, bytes) else name,
                memory.total, memory.used, index, (major, minor))


def nvidia_driver_is_old() -> bool:
    """Tell whether NVIDIA's driver says it is too old for this CUDA, in which case PyTorch would not see the card at all."""
    nvml = load_nvml()
    if nvml is None:
        return False
    try:
        return nvml.nvmlSystemGetCudaDriverVersion_v2() // 1000 < CUDA_OF_DRIVER
    except nvml.NVMLError:
        return False


def nvidia_cards() -> list[Card]:
    """List the NVIDIA cards, which is none where their driver is missing or cannot be asked."""
    nvml = load_nvml()
    if nvml is None:
        return []
    try:
        return [nvidia_card(index) for index in range(nvml.nvmlDeviceGetCount())]
    except nvml.NVMLError:
        return []


def parse_clinfo(text: str) -> list[Card]:
    """Find the AMD cards in what `clinfo` prints, which is a block of "name: value" lines for each device."""
    cards = []
    for block in re.split(r"(?m)^\s*Device Type:", text)[1:]:
        found: dict[str, str] = {}
        for line in block.splitlines()[1:]:
            name, colon, value = line.partition(":")
            if colon:
                found.setdefault(name.strip().lower(), value.strip())
        chip = re.match(r"gfx[0-9a-f]+", found.get("name", ""))
        total = found.get("global memory size", "")
        if "GPU" in block.splitlines()[0] and chip and total.isdigit():
            cards.append(Card("amd", found.get("board name") or UNNAMED_AMD_CARD, int(total), None, chip=chip.group()))
    return cards


@functools.cache  # it takes a second, and cards do not come and go
def clinfo_cards() -> tuple[Card, ...]:
    """Run `clinfo` and give the AMD cards it lists, which is none if the program is missing or fails."""
    program = shutil.which("clinfo")
    if program is None:
        return ()
    try:
        text = subprocess.run([program], capture_output=True, encoding="utf-8", errors="replace", timeout=30,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ()
    return tuple(parse_clinfo(text))


def amd_compute_nodes(nodes: Path) -> dict[str, AmdNode]:
    """Read what ROCm goes by for each AMD card that the Linux driver lets compute.

    Parameters
    ----------
    nodes : Path
        The driver's folder of compute nodes, /sys/class/kfd/kfd/topology/nodes.

    Returns
    -------
    dict[str, AmdNode]
        The cards by the name of their render device, such as "renderD128".
    """
    found_nodes: dict[str, AmdNode] = {}
    for file in sorted(nodes.glob("*/properties"), key=lambda file: (len(file.parent.name), file.parent.name)):
        try:
            found = dict(line.split() for line in file.read_text(encoding="ascii").splitlines())
            version = int(found["gfx_target_version"])  # 110003 is gfx1103, 90010 is gfx90a
            unique = int(found.get("unique_id", 0))
        except (OSError, ValueError, KeyError):
            continue
        if version:  # the driver lists the processor too, with a version of 0
            found_nodes[f"renderD{found.get('drm_render_minor')}"] = AmdNode(
                f"gfx{version // 10000}{version // 100 % 100}{version % 100:x}", len(found_nodes),
                f"GPU-{unique:016x}" if unique else "")
    return found_nodes


def amd_card_name(device: Path, names: Path) -> str:
    """Look up what the card is sold as in the list that comes with the Linux graphics libraries (libdrm)."""
    try:
        model, revision = (int((device / file).read_text(encoding="ascii"), 16) for file in ("device", "revision"))
        for line in names.read_text(encoding="utf-8", errors="replace").splitlines():
            entry = [part.strip() for part in line.split(",")]
            if len(entry) == 3 and not line.startswith("#") and (int(entry[0], 16), int(entry[1], 16)) == (model, revision):
                return entry[2]
    except (OSError, ValueError):
        pass
    return UNNAMED_AMD_CARD


def amd_cards() -> list[Card]:
    """List the AMD cards, as the Linux driver lists them or as `clinfo` does on Windows."""
    return list(clinfo_cards()) if WINDOWS else linux_amd_cards()


def linux_amd_cards(root: Path = Path("/sys/class/drm"), nodes: Path = Path("/sys/class/kfd/kfd/topology/nodes"),
                    names: Path = Path("/usr/share/libdrm/amdgpu.ids")) -> list[Card]:
    """List the AMD cards as the Linux driver's files describe them.

    Parameters
    ----------
    root : Path
        The folder with one `card*` entry for each graphics device.
    nodes : Path
        The driver's folder of compute nodes, which says what ROCm calls each card.
    names : Path
        libdrm's list of the names that cards are sold under.
    """
    cards, known = [], amd_compute_nodes(nodes)
    for total in sorted(root.glob("card*/device/mem_info_vram_total")):
        try:
            render = next((path.name for path in total.parent.glob("drm/renderD*")), "")
            chip, index, unique = known.get(render, AmdNode("", 0, ""))
            cards.append(Card("amd", amd_card_name(total.parent, names), int(total.read_text(encoding="ascii")),
                              int(total.with_name("mem_info_vram_used").read_text(encoding="ascii")),
                              index=index, chip=chip, unique=unique))
        except (OSError, ValueError):
            pass
    return cards


def largest(cards: list[Card]) -> Card | None:
    """Pick the card with the most memory, so that a laptop's built-in graphics never win over a real card."""
    return max(cards, key=lambda card: card.total, default=None)


def engine_record() -> dict[str, str]:
    """Read what the engine was installed for, which is nothing if that was never written down or cannot be read."""
    try:
        record = read_json(ENGINE_RECORD, strict=False)
    except OSError:
        record = None
    return record if isinstance(record, dict) else {}


def installed_for() -> Make:
    """Give what the engine was installed for: "nvidia", "amd" or "cpu"."""
    # An engine from before this was written down is for AMD: there was no other then.
    return engine_record().get("gpu", "amd")


def remember(make: Make) -> None:
    """Write down what the engine was installed for, and with which PyTorch."""
    write_json(ENGINE_RECORD, {"gpu": make, "torch": TORCH})


def torch_is_current() -> bool:
    """Tell whether the engine has the PyTorch this project names, since an update of the project may bring another."""
    return engine_record().get("torch") == TORCH


def in_use() -> Card | None:
    """Give the card the voices run on, as full as it is now, or None if it cannot be asked."""
    make = installed_for()
    return largest(nvidia_cards() if make == "nvidia" else amd_cards() if make == "amd" else [])


def recommended_voices(card_bytes: int) -> int:
    """Give how many voices to keep loaded on a card with this much memory."""
    return max(voices for limit, voices in VOICE_TIERS if card_bytes >= limit * 2**30)


def suited_voices() -> int:
    """Give how many voices suit the card that is in use now, or a full match's twelve if it cannot be asked.

    This is asked each time the voices start, so that a PC used with two cards
    in turn (a laptop's own, and a larger one at home) gets each card's number.
    """
    card = in_use()
    return recommended_voices(card.total) if card and card.total else VOICES_WHEN_CARD_UNKNOWN


def device() -> Literal["cpu", "cuda"]:
    """Give what PyTorch calls the device, where an AMD card answers to "cuda" as well."""
    return "cpu" if installed_for() == "cpu" else "cuda"


def environment() -> dict[str, str]:
    """Give the environment variables that tell PyTorch which card to use."""
    make, card = installed_for(), in_use()
    # PyTorch numbers NVIDIA cards fastest first unless told to count as NVML does.
    chosen = {"CUDA_DEVICE_ORDER": "PCI_BUS_ID",
              "CUDA_VISIBLE_DEVICES": str(card.index if card and make == "nvidia" else 0)}
    if make == "amd" and card and card.chip and not WINDOWS:
        # ROCm is shown this one card, by its own number where it has one: PyTorch would otherwise
        # take a laptop's built-in graphics for the larger card, since they share the PC's memory.
        chosen["ROCR_VISIBLE_DEVICES"] = card.unique or str(card.index)
    return chosen


def installed_chips(venv: Path | None = None) -> set[str]:
    """Give the AMD chips the engine has its parts for, such as {"gfx1100"}, read from what is installed.

    Parameters
    ----------
    venv : Path, optional
        The engine's virtual environment; by default the folder of `ENGINE_RECORD`.
    """
    venv = venv or ENGINE_RECORD.parent
    folders = [*venv.glob("lib/python*/site-packages"), venv / "Lib" / "site-packages"]
    return {named.group(1) for folder in folders for found in folder.glob("amd_torch_device_gfx*.dist-info")
            if (named := re.match(r"amd_torch_device_(gfx[0-9a-f]+)-", found.name))}


def missing_chip() -> str:
    """Give the chip of the AMD card that is here if the engine has no part for it, or "" if nothing is missing.

    AMD's PyTorch comes with the part for one chip. Another card than the one it
    was installed with (a laptop's own card, away from the big one at home) then
    fails on its first sum, with "invalid kernel file".
    """
    if installed_for() != "amd":
        return ""
    card, have = in_use(), installed_chips()
    return card.chip if card and card.chip and have and card.chip not in have else ""


def torch_packages(make: Make, card: Card | None = None, have: Set[str] = frozenset()) -> tuple[list[str], str]:
    """Name the PyTorch to install for this make of card.

    The build is named in full, or a PyTorch for another make would count as
    installed already. AMD's comes in parts, one for each chip.

    Parameters
    ----------
    make : Make
        What to install for.
    card : Card, optional
        The AMD card whose chip needs its part; without one, the parts for all chips are asked for.
    have : Set[str]
        The chips whose parts were installed for another card, which stay.

    Returns
    -------
    tuple[list[str], str]
        The packages to install, and the index they come from.
    """
    build = {"nvidia": CUDA_BUILD, "amd": ROCM_BUILD, "cpu": "cpu"}[make]
    chips = sorted({*have, card.chip}) if card and card.chip else ["all"]
    parts = f"[{','.join(f'device-{chip}' for chip in chips)}]" if make == "amd" else ""
    return ([f"torch{parts}=={TORCH}+{build}", f"torchaudio=={TORCHAUDIO}+{build}"],
            AMD_TORCH_INDEX if make == "amd" else TORCH_INDEX + build)

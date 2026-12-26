"""Prepare every GPT-SoVITS subprocess before its own code runs.

Python imports a module of this name at start-up when it finds one, and
gsv.gsv_env puts this folder on the PYTHONPATH of every process of the speech
engine. It does three things there: on Windows it shows the system where
Microsoft's C++ runtime is, it caps the video memory the process may take, and
it gives `torchaudio.load` back. Nothing here may stop the process it runs in.
"""

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import torch


def add_runtime_folder() -> None:
    """Let Windows find the C++ runtime, which the msvc-runtime package (engine.py) puts beside Python."""
    if os.name == "nt":
        os.add_dll_directory(sys.prefix)


def cap_video_memory() -> None:
    """Limit PyTorch to the share of the card named by DLV_VRAM_FRACTION, when that is set.

    The card that trains also draws the desktop. Without a cap, a training
    run with a batch of long clips took all 24 GiB, the compositor could not
    get a framebuffer and crashed, and the machine went to sleep with the job
    half done. With the cap the trainer gets an out-of-memory error instead,
    and only the trainer dies. What MIOpen takes for its convolutions is
    outside PyTorch's allocator and not counted, so the share leaves room for
    that as well.
    """
    fraction = os.environ.get("DLV_VRAM_FRACTION")
    if not fraction:
        return
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.set_per_process_memory_fraction(float(fraction), 0)
    except Exception as error:  # never stop a job over the safety net itself
        print(f"sitecustomize: could not cap video memory: {error}")


def load_with_soundfile(path: str | os.PathLike[str], *args: object, **kwargs: object) -> tuple[torch.Tensor, int]:
    """Read a sound file as torchaudio 2.8's `load` did.

    Returns
    -------
    tuple[torch.Tensor, int]
        The samples as float32, one row for each channel, and the sample rate.
    """
    import soundfile
    import torch

    samples, rate = soundfile.read(path, dtype="float32", always_2d=True)
    return torch.from_numpy(samples.T.copy()), rate


def restore_torchaudio_load() -> None:
    """Make `torchaudio.load` read files with soundfile.

    From version 2.9 that function hands the file to TorchCodec, one more
    package with builds of its own for every system. GPT-SoVITS only ever
    loads wav files, which soundfile reads as well.
    """
    try:
        import torchaudio
    except ImportError:
        return
    torchaudio.load = load_with_soundfile


add_runtime_folder()
cap_video_memory()
restore_torchaudio_load()

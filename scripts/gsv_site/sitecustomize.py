"""Runs at the start of every GPT-SoVITS subprocess (gsv.gsv_env puts this
folder on their PYTHONPATH). Besides helping Windows find a library, it does two things.

It gives `torchaudio.load` back. From version 2.9 that function hands the file
to TorchCodec, one more package with builds of its own for every system.
GPT-SoVITS only ever loads wav files, which soundfile reads as well.

And it caps how much video memory PyTorch may take in this process, as a fraction of
the card, when DLV_VRAM_FRACTION is set. The GPU that trains is also the GPU
that draws the desktop. Without a cap, a training run with a batch of long
clips took all 24 GiB, the compositor could not allocate a framebuffer and
crashed, and the machine went to sleep with the job half done. With the cap
the trainer gets an out-of-memory error instead, and only the trainer dies.

(Memory that MIOpen takes for convolution workspaces is outside PyTorch's
allocator and not counted, so the fraction leaves room for that as well.)
"""

import os
import sys

if os.name == "nt":
    # Where the msvc-runtime package (engine.py) puts Microsoft's C++ runtime.
    os.add_dll_directory(sys.prefix)

_fraction = os.environ.get("DLV_VRAM_FRACTION")
if _fraction:
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.set_per_process_memory_fraction(float(_fraction), 0)
    except Exception as error:  # never stop a job over the safety net itself
        print(f"sitecustomize: could not cap video memory: {error}")

try:
    import torchaudio

    def _load(path, *_args, **_kwargs):
        """(samples as float32, one row a channel; sample rate), as torchaudio 2.8 returned them."""
        import soundfile
        import torch

        samples, rate = soundfile.read(path, dtype="float32", always_2d=True)
        return torch.from_numpy(samples.T.copy()), rate

    torchaudio.load = _load
except ImportError:
    pass

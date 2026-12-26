"""Check that PyTorch can train on this graphics card (an AMD one shows up as "cuda" too).

Runs a few optimiser steps of a small convolution and transformer model, in
full precision and under autocast. Where the engine was installed without a
card (`dlv-setup --gpu cpu`), one small sum on the processor has to do.

It is the installer's last check of the speech engine, so it has to pass on
the smallest card the mod runs on, and takes well under 1 GiB. (A batch of 16
clips of 800 frames through six layers, as it was at first, needed more than
the 6 GiB a job may take of an 8 GB card, and the installation stopped there.)
"""

import time

import torch
import torch.nn as nn

STEPS: int = 12
WARM_UP_STEPS: int = 2  # left out of the timing: the card compiles its kernels in them


class Tiny(nn.Module):
    """A model with the building blocks of the speech engine, small enough for any card."""

    def __init__(self) -> None:
        super().__init__()
        self.conv = nn.Conv1d(80, 512, 5, padding=2)
        layer = nn.TransformerEncoderLayer(512, 8, 2048, batch_first=True)
        self.encoder = nn.TransformerEncoder(layer, 4)
        self.head = nn.Linear(512, 80)

    def forward(self, mel: torch.Tensor) -> torch.Tensor:
        """Give a spectrogram of the same shape as `mel` (clips, 80 bands, frames)."""
        return self.head(self.encoder(self.conv(mel).transpose(1, 2))).transpose(1, 2)


def main() -> None:
    """Train for a few steps and print how it went.

    Raises
    ------
    SystemExit
        If PyTorch does not see the card; the installer shows the message.
    AssertionError
        If the loss is not a number after training.
    """
    print("torch", torch.__version__, "| cuda", torch.version.cuda, "| hip", getattr(torch.version, "hip", None))
    if torch.__version__.endswith("+cpu"):
        print("sum:", torch.ones(8, 8).matmul(torch.ones(8, 8)).sum().item(), "-- OK, on the processor only")
        return
    if not torch.cuda.is_available():
        raise SystemExit("PyTorch does not see the graphics card. Update its driver and run `uv run dlv-setup` again.")
    device = torch.device("cuda")
    card = torch.cuda.get_device_properties(0)
    print(f"device: {card.name}, {card.total_memory / 2**30:.1f} GiB")

    model = Tiny().to(device)
    optimiser = torch.optim.AdamW(model.parameters(), 1e-4)
    mel = torch.randn(4, 80, 400, device=device)
    for label, mixed in (("fp32", False), ("autocast fp16", True)):
        for step in range(STEPS):
            if step == WARM_UP_STEPS:
                torch.cuda.synchronize()
                start = time.perf_counter()
            with torch.autocast("cuda", dtype=torch.float16, enabled=mixed):
                loss = nn.functional.mse_loss(model(mel), mel)
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
        torch.cuda.synchronize()
        per_step = (time.perf_counter() - start) / (STEPS - WARM_UP_STEPS)
        assert torch.isfinite(loss), f"{label}: loss is {loss.item()}"
        print(f"{label}: {per_step * 1000:.0f} ms/step, loss {loss.item():.3f}")
    print(f"peak VRAM {torch.cuda.max_memory_allocated() / 2**30:.2f} GiB -- OK")


if __name__ == "__main__":
    main()

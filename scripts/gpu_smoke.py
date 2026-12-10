"""Check that PyTorch can train on this GPU (ROCm on AMD shows up as "cuda").

Runs a few optimiser steps of a small conv + transformer model, the two
building blocks every candidate TTS model uses, in fp32 and under autocast.
"""

import time

import torch
import torch.nn as nn

print("torch", torch.__version__, "| hip", getattr(torch.version, "hip", None))
assert torch.cuda.is_available(), "PyTorch does not see a GPU"
dev = torch.device("cuda")
props = torch.cuda.get_device_properties(0)
print(f"device: {props.name}, {props.total_memory / 2**30:.1f} GiB")


class Tiny(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.conv = nn.Conv1d(80, 512, 5, padding=2)
        layer = nn.TransformerEncoderLayer(512, 8, 2048, batch_first=True)
        self.encoder = nn.TransformerEncoder(layer, 6)
        self.head = nn.Linear(512, 80)

    def forward(self, mel: torch.Tensor) -> torch.Tensor:
        return self.head(self.encoder(self.conv(mel).transpose(1, 2))).transpose(1, 2)


model = Tiny().to(dev)
opt = torch.optim.AdamW(model.parameters(), 1e-4)
mel = torch.randn(16, 80, 800, device=dev)

for label, amp in (("fp32", False), ("autocast fp16", True)):
    for step in range(12):
        if step == 2:  # skip warm-up (kernel compilation) when timing
            torch.cuda.synchronize()
            start = time.perf_counter()
        with torch.autocast("cuda", dtype=torch.float16, enabled=amp):
            loss = nn.functional.mse_loss(model(mel), mel)
        opt.zero_grad()
        loss.backward()
        opt.step()
    torch.cuda.synchronize()
    per_step = (time.perf_counter() - start) / 10
    assert torch.isfinite(loss), f"{label}: loss is {loss.item()}"
    print(f"{label}: {per_step * 1000:.0f} ms/step, loss {loss.item():.3f}")

print(f"peak VRAM {torch.cuda.max_memory_allocated() / 2**30:.2f} GiB -- OK")

"""A prosody model part-way between the base model and a hero's fine-tuned one.

    tools/gsv-venv/bin/python -s scripts/gsv_blend.py <base s1 ckpt> <fine-tuned ckpt> <share> <out ckpt>

Every weight becomes base + share * (fine-tuned - base): 0 is the base model,
1 the hero's. The fine-tuned model was trained from the base one, so the two
have the same layers and a point between them is a working model too.

Why: fine-tuned on a hero's lines alone, the prosody half learns the hero's
delivery and loses some of the base model's hold on words it rarely saw
(short call-outs, slang). Part of the way back keeps most of the first and
recovers most of the second (docs/research.md, section 12). `dlv-train` runs
this with the hero's `gpt_share` from heroes.py. Runs on the CPU in seconds.
"""

import sys

import torch

base_path, fine_path, share, out = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]
if not 0 <= share <= 1:
    raise SystemExit(f"share must be between 0 and 1, not {share}")
base = torch.load(base_path, map_location="cpu", weights_only=False)
fine = torch.load(fine_path, map_location="cpu", weights_only=False)
if "blend" in fine:
    raise SystemExit(f"{fine_path} is a blend already ({fine['blend']:g}); blend from the trained weights")
if set(base["weight"]) != set(fine["weight"]):
    raise SystemExit(f"{fine_path} was not trained from {base_path}: the layers differ")
for key, tuned in fine["weight"].items():
    if tuned.is_floating_point():
        start = base["weight"][key].float()
        fine["weight"][key] = (start + share * (tuned.float() - start)).to(tuned.dtype)
fine["blend"] = share  # read back by this script only; the model loader ignores it
torch.save(fine, out)
print(f"{out}: {share:g} of the trained weights, the rest the base model")

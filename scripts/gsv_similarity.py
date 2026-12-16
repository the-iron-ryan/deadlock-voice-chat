"""How close is each clip's speaker to a set of real clips?

    PYTHONPATH=tools/GPT-SoVITS:tools/GPT-SoVITS/GPT_SoVITS tools/gsv-venv/bin/python \
        scripts/gsv_similarity.py --real <dir of real wavs> takes.jsonl out.jsonl

`takes.jsonl` holds one {"id": ..., "wav": ...} per line; `out.jsonl` gets
{"id": ..., "similarity": ...}: the cosine between the clip's speaker
embedding and the average embedding of the real clips. The first line of
`out.jsonl` is {"id": "__real__", "similarity": ...}, what the real clips
score against each other (leave-one-out): the ceiling.

`dlv-eval --audition` runs this to catch reference clips that make the model
loud by making it stop sounding like the hero. Runs on the CPU, so it can
share the machine with a training job. Same embedding model and caveat as
scripts/gsv_eval.py.
"""

import argparse
import json
from pathlib import Path

import librosa
import torch
from sv import SV

parser = argparse.ArgumentParser()
parser.add_argument("--real", required=True, type=Path)
parser.add_argument("takes", type=Path)
parser.add_argument("out", type=Path)
args = parser.parse_args()

speaker_model = SV("cpu", False)


def embed(path: Path) -> torch.Tensor:
    wav, _ = librosa.load(path, sr=16000)
    emb = speaker_model.compute_embedding3(torch.from_numpy(wav).unsqueeze(0))[0]
    return emb / emb.norm()


# Very short clips give unstable embeddings.
real_paths = [p for p in sorted(args.real.glob("*.wav")) if librosa.get_duration(path=p) >= 1.5]
real = torch.stack([embed(p) for p in real_paths[:: max(1, len(real_paths) // 40)][:40]])
centroid = torch.nn.functional.normalize(real.mean(0), dim=0)
ceiling = torch.stack([
    real[i] @ torch.nn.functional.normalize(torch.cat([real[:i], real[i + 1:]]).mean(0), dim=0)
    for i in range(len(real))
]).mean()

with args.out.open("w", encoding="utf-8") as out:
    out.write(json.dumps({"id": "__real__", "similarity": float(ceiling)}) + "\n")
    for line in args.takes.read_text(encoding="utf-8").splitlines():
        take = json.loads(line)
        out.write(json.dumps({"id": take["id"], "similarity": float(embed(take["wav"]) @ centroid)}) + "\n")

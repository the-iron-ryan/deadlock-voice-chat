"""Score synthesised samples without ears: speaker similarity and intelligibility.

`dlv-eval` runs it for you. By hand, inside the GPT-SoVITS environment, from
its checkout:

    cd tools/GPT-SoVITS
    PYTHONPATH=.:GPT_SoVITS ../gsv-venv/bin/python ../../scripts/gsv_eval.py \
        --real <dir of the hero's real clips> --other <dir of another speaker's clips> \
        --lines ../../eval/chat_lines.txt <sample dir> [<sample dir> ...]

Each sample dir holds one wav per line of `--lines`, in the same order.

Speaker similarity is the cosine between a clip's speaker embedding and the
average embedding of the real clips. `--real` scored against itself
(leave-one-out) is the ceiling; `--other` is what a different voice scores.

Caveat: the embedding model is the same one GPT-SoVITS v2Pro conditions on,
so treat the numbers as a relative comparison between sample sets, not proof.
"""

import argparse
import re
from pathlib import Path

import librosa
import torch
from faster_whisper import WhisperModel
from sv import SV

parser = argparse.ArgumentParser()
parser.add_argument("--real", required=True, type=Path)
parser.add_argument("--other", type=Path)
parser.add_argument("--lines", required=True, type=Path)
parser.add_argument("samples", nargs="+", type=Path)
args = parser.parse_args()

speaker_model = SV("cpu", False)


def embed(path: Path) -> torch.Tensor:
    wav, _ = librosa.load(path, sr=16000)
    emb = speaker_model.compute_embedding3(torch.from_numpy(wav).unsqueeze(0))[0]
    return emb / emb.norm()


def clips(directory: Path, limit: int = 40) -> list[Path]:
    # Very short clips give unstable embeddings.
    paths = [p for p in sorted(directory.glob("*.wav")) if librosa.get_duration(path=p) >= 1.5]
    return paths[:: max(1, len(paths) // limit)][:limit]


real = torch.stack([embed(p) for p in clips(args.real)])
centroid = real.mean(0)


def similarity(embeddings: torch.Tensor, reference: torch.Tensor = centroid) -> float:
    return float((embeddings @ (reference / reference.norm())).mean())


leave_one_out = torch.stack([
    real[i] @ torch.nn.functional.normalize(
        torch.cat([real[:i], real[i + 1:]]).mean(0), dim=0)
    for i in range(len(real))
])
print(f"speaker similarity to real clips (n={len(real)})")
print(f"  {'real, held out (ceiling)':<28} {float(leave_one_out.mean()):.3f}")
if args.other:
    other = torch.stack([embed(p) for p in clips(args.other)])
    print(f"  {'different speaker (floor)':<28} {similarity(other):.3f}")

whisper = WhisperModel("small.en", device="cpu", compute_type="int8")
lines = [l.strip() for l in args.lines.read_text(encoding="utf-8").splitlines() if l.strip()]


def words(text: str) -> list[str]:
    return re.findall(r"[a-z']+", text.lower())


def word_errors(expected: list[str], heard: list[str]) -> int:
    """Word-level edit distance."""
    row = list(range(len(heard) + 1))
    for i, e in enumerate(expected, 1):
        previous, row[0] = row[0], i
        for j, h in enumerate(heard, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (e != h))
    return row[-1]


transcripts: dict[str, list[str]] = {}
for directory in args.samples:
    paths = sorted(directory.glob("*.wav"))
    score = similarity(torch.stack([embed(p) for p in paths]))
    errors = total = 0
    transcripts[directory.name] = []
    for path, line in zip(paths, lines):
        segments, _ = whisper.transcribe(str(path), beam_size=5)
        heard = " ".join(s.text.strip() for s in segments)
        transcripts[directory.name].append(heard)
        errors += word_errors(words(line), words(heard))
        total += len(words(line))
    print(f"  {directory.name:<28} {score:.3f}   word error rate {errors / total:.0%}")

print("\nwhat the recogniser heard")
for i, line in enumerate(lines):
    print(f"  {line}")
    for name, heard in transcripts.items():
        print(f"    {name:<12} {heard[i]}")

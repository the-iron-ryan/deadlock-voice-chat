"""Score synthesised samples without ears: speaker similarity and intelligibility.

`dlv-eval` runs it for you. By hand, inside the GPT-SoVITS environment, from
its checkout:

    cd tools/GPT-SoVITS
    PYTHONPATH=.:GPT_SoVITS ../gsv-venv/bin/python ../../scripts/gsv_eval.py \
        --real <dir of the hero's real clips> --other <dir of another speaker's clips> \
        --lines <text file, one line a sample> <sample dir> [<sample dir> ...]

Each sample dir holds one wav per line of `--lines`, in the same order.

Speaker similarity is the cosine between a clip's speaker embedding and the
average embedding of the real clips. `--real` scored against itself
(leave-one-out) is the ceiling; `--other` is what a different voice scores.
The embedding model and its caveat are described in gsv_speaker.py.
Intelligibility is the share of words a speech recogniser gets wrong.
"""

import argparse
import re
from pathlib import Path

# Keep this order: with PyTorch (which gsv_speaker brings in) imported first,
# making the WhisperModel aborts with "double free or corruption".
from faster_whisper import WhisperModel
from gsv_speaker import ceiling, centre, embed_all, real_clips

RECOGNISER_MODEL: str = "small.en"
BEAM_SIZE: int = 5


def words(text: str) -> list[str]:
    """Split a line into lower-case words, dropping its punctuation."""
    return re.findall(r"[a-z']+", text.lower())


def word_errors(expected: list[str], heard: list[str]) -> int:
    """Count the words to change, add or drop to turn `heard` into `expected` (the edit distance)."""
    row = list(range(len(heard) + 1))
    for i, e in enumerate(expected, 1):
        previous, row[0] = row[0], i
        for j, h in enumerate(heard, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (e != h))
    return row[-1]


def main() -> None:
    """Print both scores for each sample folder, then what the recogniser heard in each line."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--real", required=True, type=Path)
    parser.add_argument("--other", type=Path)
    parser.add_argument("--lines", required=True, type=Path)
    parser.add_argument("samples", nargs="+", type=Path)
    args = parser.parse_args()

    real = embed_all(real_clips(args.real))
    centroid = centre(real)
    print(f"speaker similarity to real clips (n={len(real)})")
    print(f"  {'real, held out (ceiling)':<28} {ceiling(real):.3f}")
    if args.other:
        other = embed_all(real_clips(args.other))
        print(f"  {'different speaker (floor)':<28} {float((other @ centroid).mean()):.3f}")

    whisper = WhisperModel(RECOGNISER_MODEL, device="cpu", compute_type="int8")
    lines = [line.strip() for line in args.lines.read_text(encoding="utf-8").splitlines() if line.strip()]
    transcripts: dict[str, list[str]] = {}
    for directory in args.samples:
        paths = sorted(directory.glob("*.wav"))
        score = float((embed_all(paths) @ centroid).mean())
        errors = total = 0
        transcripts[directory.name] = []
        for path, line in zip(paths, lines):
            segments, _ = whisper.transcribe(str(path), beam_size=BEAM_SIZE)
            heard = " ".join(segment.text.strip() for segment in segments)
            transcripts[directory.name].append(heard)
            errors += word_errors(words(line), words(heard))
            total += len(words(line))
        print(f"  {directory.name:<28} {score:.3f}   word error rate {errors / total:.0%}")

    print("\nwhat the recogniser heard")
    for i, line in enumerate(lines):
        print(f"  {line}")
        for name, heard in transcripts.items():
            print(f"    {name:<12} {heard[i]}")


if __name__ == "__main__":
    main()

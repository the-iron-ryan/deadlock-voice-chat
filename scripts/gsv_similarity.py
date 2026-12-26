"""Score how close each clip's speaker is to a set of real clips.

    PYTHONPATH=tools/GPT-SoVITS:tools/GPT-SoVITS/GPT_SoVITS tools/gsv-venv/bin/python \
        scripts/gsv_similarity.py --real <dir of real wavs> takes.jsonl out.jsonl

`takes.jsonl` holds one {"id": ..., "wav": ...} per line; `out.jsonl` gets
{"id": ..., "similarity": ...}: the cosine between the clip's speaker
embedding and the average embedding of the real clips. The first line of
`out.jsonl` is {"id": "__real__", "similarity": ...}, what the real clips
score against each other (leave-one-out): the ceiling.

`dlv-eval --audition` runs this to catch reference clips that make the model
loud by making it stop sounding like the hero. It runs on the processor, with
the embedding model and the caveat described in gsv_speaker.py.
"""

import argparse
import json
from pathlib import Path

from gsv_speaker import ceiling, centre, embed, embed_all, real_clips


def main() -> None:
    """Write the similarity of every take listed in the first file to the second."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--real", required=True, type=Path)
    parser.add_argument("takes", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()

    real = embed_all(real_clips(args.real))
    centroid = centre(real)
    with args.out.open("w", encoding="utf-8") as out:
        out.write(json.dumps({"id": "__real__", "similarity": ceiling(real)}) + "\n")
        for line in args.takes.read_text(encoding="utf-8").splitlines():
            take = json.loads(line)
            out.write(json.dumps({"id": take["id"], "similarity": float(embed(take["wav"]) @ centroid)}) + "\n")


if __name__ == "__main__":
    main()

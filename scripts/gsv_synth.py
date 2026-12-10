"""Synthesise lines of text with GPT-SoVITS and write one wav per line.

Runs inside the GPT-SoVITS environment, from its checkout:

    cd tools/GPT-SoVITS
    PYTHONPATH=.:GPT_SoVITS ../gsv-venv/bin/python ../../scripts/gsv_synth.py \
        --lines <file> --out <dir> [--ref <clip.wav> --ref-text "<what it says>"] \
        [--gpt X.ckpt --sovits Y.pth]

`--lines` is either a text file (one utterance per line, all using --ref) or
a .jsonl file whose objects carry `text` and optionally their own `ref` and
`ref_text`. Without --gpt/--sovits the pretrained base model is used
(zero-shot cloning).
"""

import argparse
import json
import time
from pathlib import Path

import soundfile as sf
from TTS_infer_pack.TTS import TTS

PRETRAINED = "GPT_SoVITS/pretrained_models"

parser = argparse.ArgumentParser()
parser.add_argument("--lines", required=True, type=Path)
parser.add_argument("--out", required=True, type=Path)
parser.add_argument("--ref", help="default reference clip, 3-10 seconds")
parser.add_argument("--ref-text")
parser.add_argument("--gpt", default=f"{PRETRAINED}/s1v3.ckpt")
parser.add_argument("--sovits", default=f"{PRETRAINED}/v2Pro/s2Gv2ProPlus.pth")
parser.add_argument("--seeds", default="1234", help="comma-separated; one take per seed")
parser.add_argument("--temperature", type=float, default=1.0)
parser.add_argument("--top-k", type=int, default=15)
args = parser.parse_args()
seeds = [int(s) for s in args.seeds.split(",")]

# GPT-SoVITS quietly substitutes its base model for weights it cannot find,
# which turns a typo into a silently wrong comparison.
for weights in (args.gpt, args.sovits):
    if not Path(weights).is_file():
        raise SystemExit(f"weights not found: {weights} (relative paths resolve from {Path.cwd()})")

raw = [l.strip() for l in args.lines.read_text(encoding="utf-8").splitlines() if l.strip()]
if args.lines.suffix == ".jsonl":
    lines = [json.loads(l) for l in raw]
else:
    lines = [{"text": l} for l in raw]

tts = TTS({"custom": {
    "version": "v2ProPlus",
    "device": "cuda",
    "is_half": False,  # half-precision convolutions crash MIOpen on ROCm
    "t2s_weights_path": args.gpt,
    "vits_weights_path": args.sovits,
    "bert_base_path": f"{PRETRAINED}/chinese-roberta-wwm-ext-large",
    "cnhuhbert_base_path": f"{PRETRAINED}/chinese-hubert-base",
}})

args.out.mkdir(parents=True, exist_ok=True)
for i, line in enumerate(lines, 1):
    for seed in seeds:
        start = time.perf_counter()
        sample_rate, audio = next(tts.run({
            "text": line["text"],
            "text_lang": "en",
            "ref_audio_path": line.get("ref") or args.ref,
            "prompt_text": line.get("ref_text") or args.ref_text,
            "prompt_lang": "en",
            "text_split_method": "cut0",  # chat lines are short; never split them
            "seed": seed,
            "temperature": args.temperature,
            "top_k": args.top_k,
        }))
        elapsed = time.perf_counter() - start
        # One take per line keeps the plain NN.wav name; extra takes add the seed.
        path = args.out / (f"{i:02d}.wav" if len(seeds) == 1 else f"{i:02d}-s{seed}.wav")
        sf.write(path, audio, sample_rate)
        seconds = len(audio) / sample_rate
        print(f"SYNTH {path.name} {seconds:.1f}s audio in {elapsed:.2f}s | {line['text']}", flush=True)

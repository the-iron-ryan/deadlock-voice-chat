"""Synthesise lines of text with GPT-SoVITS and write one wav per line.

Runs inside the GPT-SoVITS environment, from its checkout:

    cd tools/GPT-SoVITS
    PYTHONPATH=.:GPT_SoVITS ../gsv-venv/bin/python ../../scripts/gsv_synth.py \
        --ref <clip.wav> --ref-text "<what the clip says>" \
        --lines ../../eval/chat_lines.txt --out <dir> [--gpt X.ckpt --sovits Y.pth]

Without --gpt/--sovits it uses the pretrained base model (zero-shot cloning).
"""

import argparse
import time
from pathlib import Path

import soundfile as sf
from TTS_infer_pack.TTS import TTS

PRETRAINED = "GPT_SoVITS/pretrained_models"

parser = argparse.ArgumentParser()
parser.add_argument("--ref", required=True, help="reference clip, 3-10 seconds")
parser.add_argument("--ref-text", required=True)
parser.add_argument("--lines", required=True, type=Path, help="text file, one line per utterance")
parser.add_argument("--out", required=True, type=Path)
parser.add_argument("--gpt", default=f"{PRETRAINED}/s1v3.ckpt")
parser.add_argument("--sovits", default=f"{PRETRAINED}/v2Pro/s2Gv2ProPlus.pth")
parser.add_argument("--seed", type=int, default=1234)
parser.add_argument("--half", action="store_true", help="fp16 inference")
args = parser.parse_args()

tts = TTS({"custom": {
    "version": "v2ProPlus",
    "device": "cuda",
    "is_half": args.half,
    "t2s_weights_path": args.gpt,
    "vits_weights_path": args.sovits,
    "bert_base_path": f"{PRETRAINED}/chinese-roberta-wwm-ext-large",
    "cnhuhbert_base_path": f"{PRETRAINED}/chinese-hubert-base",
}})

args.out.mkdir(parents=True, exist_ok=True)
lines = [l.strip() for l in args.lines.read_text(encoding="utf-8").splitlines() if l.strip()]
for i, text in enumerate(lines, 1):
    start = time.perf_counter()
    sample_rate, audio = next(tts.run({
        "text": text,
        "text_lang": "en",
        "ref_audio_path": args.ref,
        "prompt_text": args.ref_text,
        "prompt_lang": "en",
        "text_split_method": "cut0",  # chat lines are short; never split them
        "seed": args.seed,
    }))
    elapsed = time.perf_counter() - start
    path = args.out / f"{i:02d}.wav"
    sf.write(path, audio, sample_rate)
    seconds = len(audio) / sample_rate
    print(f"SYNTH {path.name} {seconds:.1f}s audio in {elapsed:.2f}s | {text}", flush=True)

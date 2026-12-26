"""Hear, in writing, how a word is actually said in the game's recordings.

    tools/gsv-venv/bin/python scripts/gsv_phones.py venator [--heroes viper,priest] [--clips 8]

Finds clips whose subtitle contains the word (shortest first, so the word is
easy to spot), runs a phoneme recogniser over them and prints what it heard in
IPA. Use it before adding a line to src/deadlock_voice/config/pronunciations.rep:
the subtitle says how a name is spelled, this says how the actor says it.

The recogniser is facebook/wav2vec2-lv-60-espeak-cv-ft (about 1.2 GB),
fetched on first use into tools/phoneme-model/. It hears vowels and
consonants, not stress.
"""

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

import torch
import torchaudio
from transformers import Wav2Vec2ForCTC

ROOT: Path = Path(__file__).resolve().parent.parent
MODEL_DIR: Path = ROOT / "tools" / "phoneme-model"
MODEL_URL: str = "https://huggingface.co/facebook/wav2vec2-lv-60-espeak-cv-ft/resolve/main"
MODEL_FILES: tuple[str, ...] = ("config.json", "vocab.json", "pytorch_model.bin")
DATASETS: Path = ROOT / "data" / "dataset"
SAMPLE_RATE: int = 16000
NOT_PHONES: tuple[str, ...] = ("<pad>", "<s>", "</s>", "<unk>")


def load_model() -> tuple[Wav2Vec2ForCTC, dict[int, str]]:
    """Load the phoneme recogniser, fetching its files the first time.

    Returns
    -------
    tuple[Wav2Vec2ForCTC, dict[int, str]]
        The model, on the graphics card if there is one, and the symbol each
        of its outputs stands for.
    """
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for name in MODEL_FILES:
        if not (MODEL_DIR / name).is_file():
            print(f"Fetching {name} ...", file=sys.stderr)
            urllib.request.urlretrieve(f"{MODEL_URL}/{name}", MODEL_DIR / name)
    vocab = json.loads((MODEL_DIR / "vocab.json").read_text(encoding="utf-8"))
    symbols = {index: symbol for symbol, index in vocab.items()}
    model = Wav2Vec2ForCTC.from_pretrained(MODEL_DIR).eval()
    return model.to("cuda" if torch.cuda.is_available() else "cpu"), symbols


def phones(model: Wav2Vec2ForCTC, symbols: dict[int, str], wav: Path) -> str:
    """Write out the phonemes heard in one clip, in IPA with spaces between them."""
    audio, rate = torchaudio.load(str(wav))
    audio = torchaudio.functional.resample(audio.mean(0), rate, SAMPLE_RATE)
    audio = (audio - audio.mean()) / (audio.std() + 1e-7)
    with torch.no_grad():
        ids = model(audio[None].to(model.device)).logits[0].argmax(-1).tolist()
    out, previous = [], None
    for i in ids:  # CTC: merge repeats, drop blanks
        if i != previous and symbols[i] not in NOT_PHONES:
            out.append(symbols[i])
        previous = i
    return " ".join(out)


def main() -> None:
    """Print what the recogniser hears in a few clips of each word given."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("words", nargs="+")
    parser.add_argument("--heroes", help="comma-separated codenames (default: every extracted hero)")
    parser.add_argument("--clips", type=int, default=6, help="clips to transcribe per word")
    args = parser.parse_args()

    heroes = args.heroes.split(",") if args.heroes else sorted(p.name for p in DATASETS.iterdir())
    clips: list[dict[str, Any]] = []
    for hero in heroes:
        manifest = DATASETS / hero / "manifest.jsonl"
        if manifest.is_file():
            for line in manifest.read_text(encoding="utf-8").splitlines():
                clip = json.loads(line)
                clip["hero"], clip["wav"] = hero, DATASETS / hero / clip["wav"]
                clips.append(clip)

    model, symbols = load_model()
    for word in args.words:
        pattern = re.compile(rf"(?<![A-Za-z]){re.escape(word)}(?![A-Za-z])", re.IGNORECASE)
        hits = sorted((c for c in clips if pattern.search(c["text"])), key=lambda c: c["duration_s"])
        # Spread across heroes: different actors, one pronunciation.
        chosen: list[dict[str, Any]] = []
        seen: dict[str, int] = {}
        for clip in hits:
            if seen.get(clip["hero"], 0) < max(1, args.clips // max(1, len(heroes)) + 1):
                chosen.append(clip)
                seen[clip["hero"]] = seen.get(clip["hero"], 0) + 1
        print(f"\n== {word}: {len(hits)} clips")
        for clip in chosen[: args.clips]:
            print(f"  [{clip['hero']}] {clip['text']}\n      {phones(model, symbols, clip['wav'])}")


if __name__ == "__main__":
    main()

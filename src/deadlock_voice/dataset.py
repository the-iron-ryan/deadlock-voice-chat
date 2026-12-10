"""Reading an extracted hero dataset (see extract.py) and splitting it."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .paths import DATA_DIR


def dataset_dir(hero: str) -> Path:
    return DATA_DIR / "dataset" / hero


def load_manifest(hero: str) -> list[dict]:
    """Return the hero's clips; each has id, wav (absolute Path), text, category, duration_s."""
    root = dataset_dir(hero)
    manifest = root / "manifest.jsonl"
    if not manifest.is_file():
        raise FileNotFoundError(f"{manifest} missing - run `dlv-extract --hero {hero}` first")
    clips = []
    with manifest.open(encoding="utf-8") as f:
        for line in f:
            clip = json.loads(line)
            clip["wav"] = root / clip["wav"]
            clips.append(clip)
    return clips


def is_holdout(clip_id: str) -> bool:
    """True for the ~2.5% of clips kept out of training, for judging the model.

    Decided by a hash of the id, so the split is stable across re-extractions
    and game updates that add lines.
    """
    return int(hashlib.sha1(clip_id.encode()).hexdigest(), 16) % 40 == 0


def speakable(text: str) -> str:
    """Text as it should be handed to a TTS front end.

    Subtitles shout in capitals ("LETS ROLL BOYS!"). G2P front ends tend to
    spell all-caps words letter by letter, so shouted lines are lower-cased;
    the punctuation still carries the emphasis.
    """
    letters = [c for c in text if c.isalpha()]
    if len(letters) > 1 and all(c.isupper() for c in letters):
        text = text.capitalize()
    return text

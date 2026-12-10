"""Reading an extracted hero dataset (see extract.py) and splitting it."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from .paths import DATA_DIR


def dataset_dir(hero: str) -> Path:
    return DATA_DIR / "dataset" / hero


def load_manifest(hero: str) -> list[dict]:
    """Return the hero's clips: id, wav (absolute Path), text, category, duration_s.

    Each clip also gets `tts_text`, the transcript as the TTS model should see
    it, and `arousal`, how forcefully it is delivered (z-score, or None). Both
    come from prosody.build_labels when that has been run; otherwise
    `tts_text` is just the subtitle with its punctuation cleaned up.
    """
    root = dataset_dir(hero)
    manifest = root / "manifest.jsonl"
    if not manifest.is_file():
        raise FileNotFoundError(f"{manifest} missing - run `dlv-extract --hero {hero}` first")
    labels_path = root / "labels.json"
    labels = json.loads(labels_path.read_text(encoding="utf-8")) if labels_path.is_file() else {}
    clips = []
    with manifest.open(encoding="utf-8") as f:
        for line in f:
            clip = json.loads(line)
            clip["wav"] = root / clip["wav"]
            label = labels.get(clip["id"], {})
            clip["tts_text"] = label.get("text") or speakable(clip["text"])
            clip["arousal"] = label.get("arousal")
            clips.append(clip)
    return clips


def is_holdout(clip_id: str) -> bool:
    """True for the ~2.5% of clips kept out of training, for judging the model.

    Decided by a hash of the id, so the split is stable across re-extractions
    and game updates that add lines.
    """
    return int(hashlib.sha1(clip_id.encode()).hexdigest(), 16) % 40 == 0


def speakable(text: str) -> str:
    """Text in the one punctuation dialect the TTS front end understands.

    GPT-SoVITS's English front end knows four delivery marks: `,` (short
    pause), `.` (long pause), `!` and `?`. Everything else it mishandles:
    all-caps words are spelled letter by letter, "…" is dropped, " - " is read
    as "minus". Training text and chat text both go through here, so a mark
    means the same thing when the model learns it and when you type it.

    Capitals mean shouting, so a shouted sentence gets its "!" if it lacks one,
    and every line ends in a mark.
    """
    text = text.replace("…", "...").replace("—", ", ").replace("–", ", ")
    text = re.sub(r"\s+-+\s+", ", ", text)
    text = re.sub(r"\.{2,}", ".", text)

    shouted = False
    letters = [c for c in text if c.isalpha()]
    if len(letters) > 1 and all(c.isupper() for c in letters):
        text, shouted = text.capitalize(), True
    else:
        # A lone short capital word is usually a real initialism ("EPA", "TJ")
        # and stays. Shouting is a long capital word or a run of capital words.
        def lower(match: re.Match[str]) -> str:
            nonlocal shouted
            if sum(c.isalpha() for c in match.group()) < 4:
                return match.group()
            shouted = True
            return match.group().lower()

        text = re.sub(r"\b[A-Z][A-Z']*(?:[\s,]+[A-Z][A-Z']*)*\b", lower, text)

    text = re.sub(r"\s+", " ", text).strip()
    if text and text[-1] not in ".!?":
        text += "!" if shouted else "."
    elif shouted and text.endswith("."):
        text = text[:-1] + "!"
    return text

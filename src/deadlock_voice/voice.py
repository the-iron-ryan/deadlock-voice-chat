"""Chat message in, hero audio out.

    typed text -> shorthand + spelling -> is it a line the hero already says?
        yes -> play the original recording
        no  -> pick a reference clip (shared rare words, matching mood)
               -> synthesise with the fine-tuned model
"""

from __future__ import annotations

import math
import random
import re
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .dataset import load_manifest, speakable
from .text import ChatNormalizer

_WORD = re.compile(r"[a-z]+(?:'[a-z]+)*")

# Hero codename (as in game files) -> display name and the reference clip used
# when a message shares no distinctive words with any line. The default sets
# the hero's baseline delivery, so pick a calm, characteristic 5-9 s line.
HEROES = {
    "ratking": {"name": "Rat King", "default_reference": "ratking_select_06"},
}

# GPT-SoVITS rejects reference clips outside 3-10 s; stay clear of the edges.
_REFERENCE_SECONDS = (3.2, 9.5)

Synthesiser = Callable[[str, Path, str], bytes]  # (text, reference wav, reference text) -> wav


@dataclass
class Utterance:
    typed: str
    spoken: str
    changes: list[tuple[str, str]]
    source: str  # "replay" (original recording) or "tts"
    clip_id: str  # the replayed clip, or the reference clip for tts
    clip_text: str
    audio: bytes  # wav
    seconds: float  # time spent producing the audio


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


class HeroVoice:
    def __init__(self, hero: str, synthesise: Synthesiser):
        self.hero = hero
        self._synthesise = synthesise
        clips = load_manifest(hero)
        self._normalise = ChatNormalizer({w for c in clips for w in _words(c["text"])})

        self._lines: dict[str, list[dict]] = {}
        for clip in clips:
            self._lines.setdefault(" ".join(_words(clip["text"])), []).append(clip)

        document_frequency = Counter(w for c in clips for w in set(_words(c["text"])))
        self._idf = {w: math.log(len(clips) / n) for w, n in document_frequency.items()}

        low, high = _REFERENCE_SECONDS
        # Pings are flat by design, so they make poor delivery references.
        self._references = [
            c for c in clips if low <= c["duration_s"] <= high and c["category"] != "ping_2d"
        ]
        default_id = HEROES.get(hero, {}).get("default_reference")
        self._default = next(
            (c for c in self._references if c["id"] == default_id),
            min(self._references, key=lambda c: abs(c["duration_s"] - 6)),
        )

    def say(self, typed: str) -> Utterance:
        start = time.perf_counter()
        corrected = self._normalise(typed)
        spoken = corrected.text

        recorded = self._lines.get(" ".join(_words(spoken)))
        if recorded:
            clip = random.choice(recorded)  # some lines have several takes
            source, audio = "replay", clip["wav"].read_bytes()
            spoken = clip["text"]
        else:
            clip = self._pick_reference(spoken)
            source = "tts"
            audio = self._synthesise(speakable(spoken), clip["wav"], speakable(clip["text"]))

        return Utterance(typed, spoken, corrected.changes, source, clip["id"], clip["text"],
                         audio, time.perf_counter() - start)

    def _pick_reference(self, text: str) -> dict:
        """The clip whose delivery the synthesis should imitate.

        Only game-only words ("crumbum", "Infernus") steer the choice: a clip
        containing the same word conditions the model on how the hero really
        says it. Everything else gets the default clip, so the voice stays
        consistent instead of shifting with incidental word overlap.
        """
        signature = set(_words(text)) & self._normalise.game_only
        if not signature:
            return self._default
        shouted = text.rstrip().endswith("!")

        def score(clip: dict) -> float:
            return sum(self._idf[w] for w in signature & set(_words(clip["text"])))

        best = max(self._references, key=lambda c: (
            score(c),
            c["text"].rstrip().endswith("!") == shouted,
            -abs(c["duration_s"] - 6),
        ))
        return best if score(best) > 0 else self._default

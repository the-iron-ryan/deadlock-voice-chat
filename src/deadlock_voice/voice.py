"""Chat message in, hero audio out.

    typed text -> shorthand + spelling -> is it a line the hero already says?
        yes -> play the original recording
        no  -> split into sentences; for each one pick a reference clip
               (matching mood, shared game-only words) and synthesise it
               -> join the sentences with a measured pause
"""

from __future__ import annotations

import io
import math
import random
import re
import time
import wave
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .dataset import load_manifest, speakable
from .text import ChatNormalizer

_WORD = re.compile(r"[a-z]+(?:'[a-z]+)*")

# Hero codename (as in game files) -> display name and the reference clips that
# set the delivery of synthesised sentences, one per intensity level:
#
#   default_reference    ordinary sentences
#   forceful_reference   "!"                 a raised voice
#   shouted_reference    "!!" or ALL CAPS    a full shout
#
# Choose them by measured arousal (data/dataset/<hero>/labels.json), then check
# with `dlv-eval`. Output comes out calmer than its reference, so each clip
# sits above the level it is meant to produce. Rat King's real lines: "."
# median -0.46, "!" median +0.85 with a 90th percentile of +1.38.
HEROES = {
    "ratking": {
        "name": "Rat King",
        # -0.31: "Look on the bright side Talon. you lived long enough to be killed by a king."
        "default_reference": "ratking_kill_orion_01",
        # +1.18: "I'm throwin' these bad boys all night!"
        "forceful_reference": "ratking_use_power2_09",
        # +2.11: "I'm leading the charge baby!"
        "shouted_reference": "ratking_use_power4_15",
    },
}

# GPT-SoVITS rejects reference clips outside 3-10 s; stay clear of the edges.
_REFERENCE_SECONDS = (3.2, 9.5)
# Arousal (see prosody.arousal_scale) to aim for when a hero has no clip
# configured for an intensity level: calm, "!", and "!!" / ALL CAPS.
_LEVEL_AROUSAL = (-0.3, 1.2, 2.0)

# The hero's real pause at a sentence break has a median of 0.56 s, measured
# between words. Synthesised sentences carry about a third of a second of
# their own leading and trailing quiet, so this much inserted silence lands on
# the same total (measured with dlv-eval).
_SENTENCE_PAUSE_SECONDS = 0.22
_SENTENCE = re.compile(r"[^.!?]+(?:[.!?]+|$)")

# (text, reference wav, reference text, seed) -> wav bytes; seed -1 means random
Synthesiser = Callable[[str, Path, str, int], bytes]


def split_sentences(text: str) -> list[str]:
    return [m.group().strip() for m in _SENTENCE.finditer(text) if m.group().strip()] or [text]


def intensity(sentence: str) -> int:
    """0 ordinary, 1 for "!", 2 for "!!" or a sentence typed in capitals."""
    letters = [c for c in sentence if c.isalpha()]
    capitals = len(letters) >= 4 and sum(c.isupper() for c in letters) > 0.6 * len(letters)
    if "!!" in sentence or capitals:
        return 2
    return 1 if "!" in sentence else 0


def join_wavs(parts: list[bytes], pause_seconds: float) -> bytes:
    """Concatenate wav files of one format, with silence between them."""
    if len(parts) == 1:
        return parts[0]
    out = io.BytesIO()
    with wave.open(out, "wb") as joined:
        for n, part in enumerate(parts):
            with wave.open(io.BytesIO(part), "rb") as w:
                if n == 0:
                    joined.setparams(w.getparams())
                else:
                    frame_bytes = joined.getsampwidth() * joined.getnchannels()
                    silence = int(pause_seconds * joined.getframerate())
                    joined.writeframes(bytes(silence * frame_bytes))
                joined.writeframes(w.readframes(w.getnframes()))
    return out.getvalue()


@dataclass
class Utterance:
    typed: str
    spoken: str
    changes: list[tuple[str, str]]
    source: str  # "replay" (original recording) or "tts"
    clip_id: str  # the replayed clip, or the reference clip(s) for tts, " + "-joined
    clip_text: str
    audio: bytes  # wav
    seconds: float  # time spent producing the audio


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


class HeroVoice:
    def __init__(self, hero: str, synthesise: Synthesiser, mood_references: bool = True):
        """`mood_references=False` uses the default clip for every sentence (for testing)."""
        self.hero = hero
        self._synthesise = synthesise
        self._mood_references = mood_references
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
        config = HEROES.get(hero, {})
        # One reference per intensity level. Without a configured clip, take
        # the candidate whose measured arousal is nearest the level's target.
        self.level_references = [
            self._named(config.get(key))
            or min(self._references, key=lambda c: abs((c["arousal"] or 0.0) - target))
            for key, target in zip(
                ("default_reference", "forceful_reference", "shouted_reference"), _LEVEL_AROUSAL
            )
        ]
        self.default_reference = self.level_references[0]

    def _named(self, clip_id: str | None) -> dict | None:
        return next((c for c in self._references if c["id"] == clip_id), None)

    def say(self, typed: str, seed: int = -1) -> Utterance:
        start = time.perf_counter()
        corrected = self._normalise(typed)
        spoken = corrected.text

        recorded = self._lines.get(" ".join(_words(spoken)))
        if recorded:
            clip = random.choice(recorded)  # some lines have several takes
            return Utterance(typed, clip["text"], corrected.changes, "replay", clip["id"],
                             clip["text"], clip["wav"].read_bytes(), time.perf_counter() - start)

        audio, clips = self.synthesise(spoken, seed)
        used = list(dict.fromkeys(c["id"] for c in clips))
        return Utterance(typed, speakable(spoken), corrected.changes, "tts", " + ".join(used),
                         clips[0]["text"], audio, time.perf_counter() - start)

    def synthesise(self, text: str, seed: int = -1) -> tuple[bytes, list[dict]]:
        """Synthesise `text` as is (no spelling fixes, no replay): (wav, reference clips used).

        One sentence at a time. The hero's clips are almost all single
        sentences, so given several the model tends to stop at the first full
        stop and drop or cram the rest. Separately, each sentence comes out
        whole, gets its own mood, and the pause between them is exact.
        """
        clips, parts = [], []
        for raw in split_sentences(text):
            # Intensity is read before clean-up, which folds "!!" and capitals
            # into a single "!".
            level = intensity(raw) if self._mood_references else 0
            sentence = speakable(raw)
            clip = self.pick_reference(sentence, level)
            clips.append(clip)
            parts.append(self._synthesise(sentence, clip["wav"], clip["tts_text"], seed))
        return join_wavs(parts, _SENTENCE_PAUSE_SECONDS), clips

    def pick_reference(self, sentence: str, level: int = 0) -> dict:
        """The clip whose delivery the synthesis should imitate.

        GPT-SoVITS copies the reference's energy as much as its voice, so the
        clip is chosen for the sentence's intensity level (see `intensity`).

        Game-only words ("crumbum", "Infernus") override that: a clip in which
        the hero says the same word shows the model how he really says it.
        Among such clips the one closest to the wanted intensity wins.
        Ordinary words never steer the choice, so the voice doesn't shift
        with incidental overlap.
        """
        mood = self.level_references[level]
        signature = set(_words(sentence)) & self._normalise.game_only
        if not signature:
            return mood
        wanted = mood["arousal"] or 0.0

        def score(clip: dict) -> float:
            return sum(self._idf[w] for w in signature & set(_words(clip["text"])))

        best = max(self._references, key=lambda c: (
            score(c),
            -abs((c["arousal"] or 0.0) - wanted),
            -abs(c["duration_s"] - 6),
        ))
        return best if score(best) > 0 else mood

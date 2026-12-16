"""Chat message in, hero audio out.

    typed text -> shorthand + spelling -> is it a line the hero already says?
        yes -> play the original recording
        no  -> split into sentences; for each one pick a reference clip
               (matching mood, shared game-only words) and synthesise it
               -> join the sentences with a measured pause

A hero with a recorded laugh (see heroes.py) plays it wherever the message
laughs ("hahaha", "lol"); the words either side go through the steps above.

`HeroVoice.say` returns the whole message as one wav (the chat page).
`HeroVoice.stream` hands the same speech over a sentence at a time, each as
soon as it is made, so that the first can be playing while the next is
synthesised (the game).
"""

from __future__ import annotations

import io
import json
import math
from array import array
import random
import re
import subprocess
import time
import wave
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

from . import bleep
from .dataset import (
    dataset_dir, load_cast_counts, load_game_terms, load_manifest, load_sounds, speakable,
)
from .heroes import HEROES
from .text import ChatNormalizer, spell_numbers, split_laughs

_WORD = re.compile(r"[a-z]+(?:'[a-z]+)*")

# GPT-SoVITS rejects reference clips outside 3-10 s; stay clear of the edges.
_REFERENCE_SECONDS = (3.2, 9.5)
# Arousal (see prosody.arousal_scale) to aim for when a hero has no clip
# configured for an intensity level: calm, "!", and "!!" / ALL CAPS.
_LEVEL_AROUSAL = (-0.3, 1.2, 2.0)
_LEVEL_KEYS = ("default_reference", "forceful_reference", "shouted_reference")
# Silence between the clips of a joined reference (see HeroVoice.reference).
_COMPOSITE_GAP_SECONDS = 0.15

# Silence inserted between sentences when a hero has no `sentence_pause`.
_SENTENCE_PAUSE_SECONDS = 0.45
# Synthesised sentences come with a variable quarter second or so of quiet at
# each end. It is cut back to this much, so that the pause between sentences
# is the inserted silence and nothing else.
_EDGE_SECONDS = 0.04
# Further rounds for a sentence none of whose takes was of a plausible length.
_IMPLAUSIBLE_RETRIES = 2
# A take is cut off this long after it has become implausibly long.
_CUT_OFF_SECONDS = 0.5
_SENTENCE = re.compile(r"[^.!?]+(?:[.!?]+|$)")

# (text, reference wav, reference text, seed, takes, seconds at which to cut a take off)
#     -> that many wavs, each a separate attempt at the text; seed -1 means random
Synthesiser = Callable[[str, Path, str, int, int, float], list[bytes]]
# (wavs, the text spoken in each) -> for each, where every letter of every word is
Locator = Callable[[list[bytes], str], list[list[list[bleep.Letter]]]]

# Takes of a sentence with a bleep in it. The sounds left on either side of the
# bleep are short and sometimes hardly there: the take where they are clearest is used.
_BLEEP_TAKES = 4


def split_sentences(text: str) -> list[str]:
    return [m.group().strip() for m in _SENTENCE.finditer(text) if m.group().strip()] or [text]


def intensity(sentence: str) -> int:
    """0 ordinary, 1 for "!", 2 for "!!" or a sentence typed in capitals."""
    letters = [c for c in sentence if c.isalpha()]
    capitals = len(letters) >= 4 and sum(c.isupper() for c in letters) > 0.6 * len(letters)
    if "!!" in sentence or capitals:
        return 2
    return 1 if "!" in sentence else 0


def _sample_rate(wav: bytes) -> int:
    with wave.open(io.BytesIO(wav), "rb") as w:
        return w.getframerate()


def convert_wav(source: Path | bytes, rate: int, start: float = 0.0, end: float | None = None) -> bytes:
    """`source` (a wav file or its bytes) as 16-bit mono at `rate`, optionally cut to start..end seconds."""
    command = ["ffmpeg", "-v", "error", "-i", "pipe:0" if isinstance(source, bytes) else str(source)]
    if start:
        command += ["-ss", f"{start:.3f}"]
    if end is not None:
        command += ["-to", f"{end:.3f}"]
    command += ["-ac", "1", "-ar", str(rate), "-f", "s16le", "pipe:1"]
    frames = subprocess.run(command, input=source if isinstance(source, bytes) else None,
                            capture_output=True, check=True).stdout
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    return out.getvalue()


def wav_seconds(wav: bytes) -> float:
    with wave.open(io.BytesIO(wav), "rb") as w:
        return w.getnframes() / w.getframerate()


def trim_silence(wav: bytes, keep_seconds: float = _EDGE_SECONDS) -> bytes:
    """`wav` (16-bit mono) without its leading and trailing quiet, bar `keep_seconds` at each end.

    Quiet is anything 40 dB below the clip's peak, judged in 10 ms steps.
    """
    with wave.open(io.BytesIO(wav), "rb") as w:
        params, frames = w.getparams(), w.readframes(w.getnframes())
    if params.sampwidth != 2 or params.nchannels != 1:
        return wav
    samples = array("h", frames)
    step = params.framerate // 100
    threshold = max(max(samples, default=0), -min(samples, default=0)) / 100
    loud = [
        max(samples[i : i + step]) > threshold or -min(samples[i : i + step]) > threshold
        for i in range(0, len(samples), step)
    ]
    if threshold == 0 or True not in loud:
        return wav
    keep = int(keep_seconds * params.framerate)
    start = max(0, loud.index(True) * step - keep)
    end = min(len(samples), (len(loud) - loud[::-1].index(True)) * step + keep)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(params.framerate)
        w.writeframes(samples[start:end].tobytes())
    return out.getvalue()


def count_pauses(wav: bytes, min_seconds: float = 0.08) -> int:
    """How many times the speech in `wav` (16-bit mono) stops for `min_seconds` or more.

    A stop is a stretch at least 20 dB under the clip's peak, judged in 10 ms
    steps; quiet at the very start or end does not count. Cheap enough to run
    on every sentence. Asked "did each typed comma get a pause?" it agrees
    with forced alignment about three times in four (nine in ten for the
    clearest voices, six in ten for Viscous and The Doorman).
    """
    with wave.open(io.BytesIO(wav), "rb") as w:
        params, frames = w.getparams(), w.readframes(w.getnframes())
    if params.sampwidth != 2 or params.nchannels != 1:
        return 0
    samples = array("h", frames)
    step = params.framerate // 100
    threshold = max(max(samples, default=0), -min(samples, default=0)) / 10
    needed = round(min_seconds * 100)
    pauses, run, started = 0, 0, False
    for i in range(0, len(samples) - step + 1, step):
        if max(samples[i : i + step]) > threshold or -min(samples[i : i + step]) > threshold:
            if started and run >= needed:
                pauses += 1
            run, started = 0, True
        else:
            run += 1
    return pauses


def _speech_end(samples: array, rate: int) -> int:
    """Index just past the last 10 ms of `samples` within 20 dB of their peak.

    Where the last word ends, near enough, when what follows it is an echo
    dying away.
    """
    step = rate // 100
    threshold = max(max(samples, default=0), -min(samples, default=0)) / 10
    for i in range(len(samples) - len(samples) % step - step, -1, -step):
        if max(samples[i : i + step]) > threshold or -min(samples[i : i + step]) > threshold:
            return i + step
    return len(samples)


def join_wavs(parts: list[bytes], pause_seconds: float, ringing: bool = False) -> bytes:
    """Join wav files of one format with `pause_seconds` of silence between them.

    `ringing` is for a voice recorded with an echo (Rem). His sentences end
    in up to a second of echo, of very uneven length, and in his recordings
    the next sentence starts while it is still dying away. So the pause is
    counted from where the speech itself ends (see `_speech_end`), and the
    next part is mixed in over the tail.
    """
    if len(parts) == 1:
        return parts[0]
    with wave.open(io.BytesIO(parts[0]), "rb") as w:
        params = w.getparams()
    ringing = ringing and params.sampwidth == 2 and params.nchannels == 1
    gap = int(pause_seconds * params.framerate) * params.nchannels
    joined = array("h") if params.sampwidth == 2 else bytearray()
    speech_end = 0  # in `joined`, where the latest part's speech stops
    for n, part in enumerate(parts):
        with wave.open(io.BytesIO(part), "rb") as w:
            frames = w.readframes(w.getnframes())
        if params.sampwidth != 2:
            joined += (bytes(gap * params.sampwidth) if n else b"") + frames
            continue
        samples = array("h", frames)
        start = len(joined) + gap if n else 0
        if n and ringing:
            start = speech_end + gap
        if start > len(joined):
            joined.extend(array("h", bytes((start - len(joined)) * 2)))
        mixed = min(len(joined) - start, len(samples))
        for i in range(mixed):
            joined[start + i] = max(-32768, min(32767, joined[start + i] + samples[i]))
        joined.extend(samples[mixed:])
        if ringing:
            speech_end = start + _speech_end(samples, params.framerate)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(params.nchannels)
        w.setsampwidth(params.sampwidth)
        w.setframerate(params.framerate)
        w.writeframes(joined.tobytes() if params.sampwidth == 2 else bytes(joined))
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


@dataclass
class _Piece:
    """One stretch of a message: a replayed recording, a laugh, or synthesised speech."""

    spoken: str
    changes: list[tuple[str, str]]
    source: str
    clip_ids: list[str]
    clip_text: str
    audio: bytes


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


class HeroVoice:
    def __init__(self, hero: str, synthesise: Synthesiser, mood_references: bool = True,
                 locate: Locator | None = None):
        """`mood_references=False` uses the default clip for every sentence (for testing).

        Without `locate`, words that should be bleeped are left out.
        """
        self.hero = hero
        self._synthesise = synthesise
        self._locate = locate
        self._mood_references = mood_references
        # heroes.py decides; what it leaves unset comes from the last
        # `dlv-eval --audition --apply`, if there was one.
        audition = dataset_dir(hero) / "references.json"
        config = {
            **(json.loads(audition.read_text(encoding="utf-8")) if audition.is_file() else {}),
            **HEROES.get(hero, {}),
        }
        clips = load_manifest(hero)
        # The hero's own vocabulary plus the game's common terms: hero names,
        # items, and words most heroes say.
        own_words = {w for c in clips for w in _words(c["text"])}
        self._normalise = ChatNormalizer(own_words | load_game_terms())
        # Words that are this hero's own: game vocabulary that at most one
        # other hero ever says ("crumbum", "pruno"). Names the whole cast
        # uses ("Infernus") are not.
        cast = load_cast_counts()
        self._signature_words = {
            w for w in self._normalise.game_only & own_words if cast.get(w, 1) <= 2
        }

        self._lines: dict[str, list[dict]] = {}
        for clip in clips:
            self._lines.setdefault(" ".join(_words(clip["text"])), []).append(clip)

        document_frequency = Counter(w for c in clips for w in set(_words(c["text"])))
        self._idf = {w: math.log(len(clips) / n) for w, n in document_frequency.items()}

        low, high = _REFERENCE_SECONDS
        self._clips = {c["id"]: c for c in clips}
        # Lines recorded with an effect on the voice (The Doorman's ultimate
        # speeches echo): given one as a reference the synthesiser imitates
        # the echo and garbles the words.
        self._effect_marks = tuple(config.get("effect_clips", ()))
        # Pings are flat by design, so they make poor delivery references.
        # Clips with a laugh or sigh in them say more than their transcript.
        self._references = [
            c for c in clips
            if low <= c["duration_s"] <= high and c["category"] != "ping_2d"
            and not c.get("sound") and self.is_dry(c)
        ]
        # One reference per intensity level. Without a configured clip, take
        # the candidate whose measured arousal is nearest the level's target.
        self.level_references = [
            self.reference(config.get(key))
            or min(self._references, key=lambda c: abs((c["arousal"] or 0.0) - target))
            for key, target in zip(_LEVEL_KEYS, _LEVEL_AROUSAL)
        ]
        self.default_reference = self.level_references[0]
        self.sentence_pause = config.get("sentence_pause", _SENTENCE_PAUSE_SECONDS)
        # A voice recorded with an echo: sentences are joined over the tail.
        self._echo = bool(config.get("echo"))
        # Extra takes of a sentence with commas, to pick one that pauses at them.
        self._comma_retries = int(config.get("comma_retries", 0))
        # How long the hero takes over a letter, from their recordings and the
        # speed they are synthesised at: the yardstick for a take's length.
        paces = [c["duration_s"] / n for c in clips if (n := sum(ch.isalpha() for ch in c["text"])) >= 10]
        self._letter_seconds = (sorted(paces)[len(paces) // 2] if paces else 0.1) / float(config.get("speed", 1.0))

        # A recorded laugh, if the hero has one configured: a wordless clip
        # from sounds.jsonl, optionally trimmed to (start, end) seconds.
        self._laugh: dict | None = None
        if config.get("laugh"):
            sounds = load_sounds(hero)
            self._laugh = sounds.get(config["laugh"]) or next(
                (c for c in clips if c["id"] == config["laugh"]), None)
            if self._laugh is None:
                raise ValueError(f"{hero}: laugh clip '{config['laugh']}' is not in the dataset")
        self._laugh_trim: tuple[float, float | None] = config.get("laugh_trim", (0.0, None))

    def is_dry(self, clip: dict) -> bool:
        """False for a clip recorded with a voice effect (heroes.py `effect_clips`)."""
        return not any(mark in clip["id"] for mark in self._effect_marks)

    def reference(self, named: str | list[str] | tuple[str, ...] | None) -> dict | None:
        """The reference clip a hero's config names: one clip id, or several to be joined.

        A hero's most forceful lines are often short shouts, under the three
        seconds a reference needs. Several of them played back to back make a
        reference that is long enough and still all shout.
        """
        if not named:
            return None
        if isinstance(named, str):
            return next((c for c in self._references if c["id"] == named), None)
        parts = [self._clips[i] for i in named]
        seconds = sum(c["duration_s"] for c in parts) + _COMPOSITE_GAP_SECONDS * (len(parts) - 1)
        if not _REFERENCE_SECONDS[0] <= seconds <= _REFERENCE_SECONDS[1]:
            raise ValueError(f"{self.hero}: joined reference {'+'.join(named)} is {seconds:.1f} s; "
                             f"it must be {_REFERENCE_SECONDS[0]}-{_REFERENCE_SECONDS[1]} s")
        wav = dataset_dir(self.hero) / "references" / ("+".join(named) + ".wav")
        if not wav.is_file():
            wav.parent.mkdir(exist_ok=True)
            wav.write_bytes(join_wavs([c["wav"].read_bytes() for c in parts], _COMPOSITE_GAP_SECONDS))
        arousal = [c["arousal"] for c in parts if c["arousal"] is not None]
        return {
            "id": "+".join(named),
            "wav": wav,
            "text": " ".join(c["text"] for c in parts),
            "tts_text": " ".join(c["tts_text"] for c in parts),
            "duration_s": round(seconds, 3),
            "arousal": sum(arousal) / len(arousal) if arousal else None,
            "category": "joined",
        }

    def say(self, typed: str, seed: int = -1) -> Utterance:
        start = time.perf_counter()
        pieces = [self._laugh_piece() if laugh else self._speak(text, seed) for text, laugh in self._cut(typed)]
        audio = pieces[0].audio
        if len(pieces) > 1:
            # Recordings are 44.1 kHz and synthesis is not; join at the rate of
            # the synthesised speech, or of the first piece if nothing was.
            rate = _sample_rate(next((p.audio for p in pieces if p.source == "tts"), audio))
            audio = join_wavs(
                [p.audio if _sample_rate(p.audio) == rate else convert_wav(p.audio, rate)
                 for p in pieces],
                self.sentence_pause,
            )
        return Utterance(
            typed,
            " ".join(p.spoken for p in pieces),
            [change for p in pieces for change in p.changes],
            "replay" if all(p.source != "tts" for p in pieces) else "tts",
            " + ".join(dict.fromkeys(i for p in pieces for i in p.clip_ids)),
            next((p.clip_text for p in pieces if p.source != "laugh"), pieces[0].clip_text),
            audio,
            time.perf_counter() - start,
        )

    def stream(self, typed: str, seed: int = -1) -> Iterator[bytes]:
        """What `say` would speak, as wavs to play one after another with `sentence_pause` between.

        Each is handed over as soon as it is ready: a recording at once, a
        synthesised sentence when it is made. They are not all of one sample
        rate (recordings are 44.1 kHz).

        A voice recorded with an echo (Rem) comes a whole stretch of words at
        a time: its sentences are laid over each other's tails, which cannot
        be done to a sentence that is already playing.
        """
        for text, laugh in self._cut(typed):
            if laugh:
                yield self._laugh_piece().audio
                continue
            spoken = self._normalise(text).text
            recorded = self._recorded(spoken)
            if recorded:
                yield recorded["wav"].read_bytes()
            elif self._echo:
                yield self.synthesise(spoken, seed)[0]
            else:
                for audio, _ in self.sentences(spoken, seed):
                    yield audio

    def _cut(self, typed: str) -> list[tuple[str, bool]]:
        """`typed` as stretches of (text, is it a laugh to play from the recording?).

        A hero with a recorded laugh plays it wherever the message laughs,
        and the words around it are spoken as separate pieces. Once per
        message: the laugh can be long.
        """
        cut = split_laughs(typed) if self._laugh else []
        if not any(laugh for _, laugh in cut):
            return [(typed, False)]
        stretches, laughed = [], False
        for text, laugh in cut:
            if not laugh or not laughed:
                stretches.append((text, laugh))
            laughed = laughed or laugh
        return stretches

    def _recorded(self, spoken: str) -> dict | None:
        """A recording of the hero saying exactly this, if there is one (some lines have several takes)."""
        if bleep.unmarked(spoken) != spoken:
            return None
        recorded = self._lines.get(" ".join(_words(spoken)))
        return random.choice(recorded) if recorded else None

    def _speak(self, typed: str, seed: int) -> _Piece:
        """Words: the original recording if the hero has this very line, else synthesis."""
        corrected = self._normalise(typed)
        spoken = corrected.text

        clip = self._recorded(spoken)
        if clip:
            return _Piece(clip["text"], corrected.changes, "replay", [clip["id"]],
                          clip["text"], clip["wav"].read_bytes())

        audio, clips = self.synthesise(spoken, seed)
        return _Piece(bleep.shown(speakable(spoken)), corrected.changes, "tts", [c["id"] for c in clips],
                      clips[0]["text"], audio)

    def _laugh_piece(self) -> _Piece:
        clip = self._laugh
        audio = clip["wav"].read_bytes()
        start, end = self._laugh_trim
        if start or end is not None:
            audio = convert_wav(audio, _sample_rate(audio), start, end)
        return _Piece("(laughs)", [], "laugh", [clip["id"]], f"<{clip.get('sound', 'laughs')}>", audio)

    def synthesise(self, text: str, seed: int = -1) -> tuple[bytes, list[dict]]:
        """Synthesise `text` as is (no spelling fixes, no replay): (wav, reference clips used).

        One sentence at a time. The hero's clips are almost all single
        sentences, so given several the model tends to stop at the first full
        stop and drop or cram the rest. Separately, each sentence comes out
        whole, gets its own mood, and the pause between them is exact: each
        is trimmed of its own quiet, then the hero's `sentence_pause` goes in.
        """
        parts, clips = zip(*self.sentences(text, seed))
        return join_wavs(list(parts), self.sentence_pause, ringing=self._echo), list(clips)

    def sentences(self, text: str, seed: int = -1) -> Iterator[tuple[bytes, dict]]:
        """`text` sentence by sentence, each as soon as it is made: (wav, reference clip used)."""
        for raw in split_sentences(text):
            # Intensity is read before clean-up, which folds "!!" and capitals
            # into a single "!".
            level = intensity(raw) if self._mood_references else 0
            sentence = speakable(raw)
            clip = self.pick_reference(sentence, level)
            if bleep.unmarked(sentence) == sentence:
                yield self._sentence(sentence, clip, seed), clip
            else:
                yield self._bleeped(sentence, clip, seed), clip

    def _bleeped(self, sentence: str, clip: dict, seed: int) -> bytes:
        """One sentence with words marked for a bleep (bleep.py).

        The words under the bleep are never played uncovered: if they cannot
        be found in the sound, the sentence is said without them.
        """
        text = bleep.unmarked(sentence)
        shortest, longest = self._plausible(text)
        try:
            if self._locate is not None:
                takes = [trim_silence(take) for take in self._synthesise(
                    text, clip["wav"], clip["tts_text"], seed, _BLEEP_TAKES, longest + _CUT_OFF_SECONDS)]
                takes = [take for take in takes if shortest <= wav_seconds(take) <= longest]
                found = self._locate(takes, text) if takes else []
                covered = [bleep.cover(take, sentence, words) for take, words in zip(takes, found)]
                if covered:
                    return max(covered, key=lambda c: c[1])[0]
        except (ValueError, RuntimeError) as error:
            print(f"[bleep] not placed: {error}", flush=True)
        rest = bleep.without_marked(sentence)
        return self._sentence(rest, clip, seed) if re.search("[A-Za-z]", rest) else bleep.tone()

    def _sentence(self, sentence: str, clip: dict, seed: int) -> bytes:
        """One sentence, trimmed of its own quiet.

        Three things are caught by having more than one take to choose from.
        The model sometimes runs straight through a comma: with
        `comma_retries`, a sentence with commas is made that many extra times
        (all together, in little more time than once), and the first take
        with the most pauses is kept. About one take in two hundred runs
        away, with seconds of noise or a drawn-out "aaah" before the words,
        and now and then one stops after a word or two: a take far longer
        or shorter than the sentence could be is thrown out, and if none is
        left the sentence is made again.
        """
        commas = sentence.count(",")
        takes = 1 + (self._comma_retries if commas else 0)
        shortest, longest = self._plausible(sentence)
        spare = b""
        for attempt in range(1 + _IMPLAUSIBLE_RETRIES):
            take_seed = seed if seed < 0 else seed + 1000 * attempt
            best, most = b"", -1
            for audio in self._synthesise(sentence, clip["wav"], clip["tts_text"], take_seed, takes,
                                          longest + _CUT_OFF_SECONDS):
                audio = trim_silence(audio)
                if not shortest <= wav_seconds(audio) <= longest:
                    spare = spare or audio
                    continue
                pauses = min(count_pauses(audio), commas)
                if pauses > most:
                    best, most = audio, pauses
            if best:
                return best
        return spare

    def _plausible(self, sentence: str) -> tuple[float, float]:
        """The shortest and longest, in seconds, that a take of `sentence` can really be.

        Against what the hero's own recordings take per letter, with 0.3 s
        for each comma: no less than 0.35 of that, no more than 1.6 times it
        and half a second. Of 5,900 stored one-sentence test takes across
        fifteen heroes the shortest whole one is at 0.42 (the two below 0.35
        stop after a word or two), and of 1,080 stored takes the upper limit
        marks two, both with over a second of noise in front of the words.
        """
        # Digits counted as the words they are said as: "679" is not nothing.
        letters = sum(c.isalpha() for c in spell_numbers(sentence))
        usual = letters * self._letter_seconds + 0.3 * sentence.count(",")
        return 0.35 * usual, 0.5 + 1.6 * usual

    def pick_reference(self, sentence: str, level: int = 0) -> dict:
        """The clip whose delivery the synthesis should imitate.

        GPT-SoVITS copies the reference's energy as much as its voice, so the
        clip is chosen for the sentence's intensity level (see `intensity`).

        The hero's own words ("crumbum") override that: a clip in which the
        hero says the same word shows the model how he really says it. Among
        such clips the one closest to the wanted intensity wins. Ordinary
        words, and game words the whole cast shares ("Infernus"), never steer
        the choice, so the delivery tuned on the level references holds.
        """
        mood = self.level_references[level]
        signature = set(_words(sentence)) & self._signature_words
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

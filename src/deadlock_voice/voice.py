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
import math
import random
import re
import subprocess
import time
import wave
from array import array
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, NotRequired, TypedDict

from . import bleep, config
from .audio import peak, read_wav, write_wav
from .dataset import (
    dataset_dir, load_cast_counts, load_game_terms, load_manifest, load_sounds, speakable,
)
from .files import read_json
from .heroes import HEROES
from .text import ChatNormalizer, spell_numbers, split_laughs

SETTINGS: dict[str, Any] = config.load("synthesis")

REFERENCE_SECONDS: tuple[float, float] = (
    SETTINGS["reference"]["min_seconds"], SETTINGS["reference"]["max_seconds"])
JOINED_GAP_SECONDS: float = SETTINGS["reference"]["joined_gap_seconds"]
PREFERRED_REFERENCE_SECONDS: float = SETTINGS["reference"]["preferred_seconds"]
# One entry per intensity level: calm, "!", and "!!" or capitals. The keys are
# the names heroes.py and a hero's references.json use for the level's clip.
LEVEL_KEYS: tuple[str, str, str] = ("default_reference", "forceful_reference", "shouted_reference")
LEVEL_AROUSAL: tuple[float, float, float] = (
    SETTINGS["level_arousal"]["calm"],
    SETTINGS["level_arousal"]["forceful"],
    SETTINGS["level_arousal"]["shouted"],
)
CAPITALS_MIN_LETTERS: int = SETTINGS["capitals"]["min_letters"]
CAPITALS_SHARE: float = SETTINGS["capitals"]["share"]
SIGNATURE_WORD_MAX_HEROES: int = SETTINGS["signature_word_max_heroes"]

SENTENCE_PAUSE_SECONDS: float = SETTINGS["pauses"]["sentence_seconds"]
EDGE_SECONDS: float = SETTINGS["pauses"]["edge_seconds"]

STEPS_PER_SECOND: int = SETTINGS["silence"]["steps_per_second"]
# A level so many dB under the peak is the peak divided by this much.
TRIM_PEAK_DIVISOR: float = 10 ** (SETTINGS["silence"]["trim_below_peak_db"] / 20)
PAUSE_PEAK_DIVISOR: float = 10 ** (SETTINGS["silence"]["pause_below_peak_db"] / 20)
MIN_PAUSE_SECONDS: float = SETTINGS["silence"]["min_pause_seconds"]

IMPLAUSIBLE_RETRIES: int = SETTINGS["takes"]["implausible_retries"]
CUT_OFF_SECONDS: float = SETTINGS["takes"]["cut_off_seconds"]
BLEEP_TAKES: int = SETTINGS["takes"]["bleep"]
# A fixed seed moves on by this much for each further round, so that a retry is a new take.
RETRY_SEED_STEP: int = 1000

COMMA_SECONDS: float = SETTINGS["plausible_length"]["comma_seconds"]
SHORTEST_FACTOR: float = SETTINGS["plausible_length"]["shortest_factor"]
LONGEST_FACTOR: float = SETTINGS["plausible_length"]["longest_factor"]
LONGEST_EXTRA_SECONDS: float = SETTINGS["plausible_length"]["longest_extra_seconds"]
PACE_MIN_LETTERS: int = SETTINGS["plausible_length"]["pace_min_letters"]
DEFAULT_LETTER_SECONDS: float = SETTINGS["plausible_length"]["default_letter_seconds"]

WORD_PATTERN: re.Pattern[str] = re.compile(r"[a-z]+(?:'[a-z]+)*")
SENTENCE_PATTERN: re.Pattern[str] = re.compile(r"[^.!?]+(?:[.!?]+|$)")

Level = Literal[0, 1, 2]
Source = Literal["replay", "tts", "laugh"]

# (text, reference wav, reference text, seed, takes, seconds at which to cut a take off)
#     -> that many wavs, each a separate attempt at the text; seed -1 means random
Synthesiser = Callable[[str, Path, str, int, int, float], list[bytes]]
# (wavs, the text spoken in each) -> for each, where every letter of every word is
Locator = Callable[[list[bytes], str], list[list[list[bleep.Letter]]]]


class Clip(TypedDict):
    """One recording of a hero, as the dataset lists it, or a reference joined from several."""

    id: str
    wav: Path
    text: str
    tts_text: str
    duration_s: float
    arousal: float | None
    category: str
    sound: NotRequired[str]


def split_sentences(text: str) -> list[str]:
    """Split text after each run of full stops, exclamation marks and question marks."""
    return [m.group().strip() for m in SENTENCE_PATTERN.finditer(text) if m.group().strip()] or [text]


def intensity(sentence: str) -> Level:
    """Rate a sentence 0 for ordinary, 1 for "!", or 2 for "!!" or one typed in capitals."""
    letters = [c for c in sentence if c.isalpha()]
    capitals = (len(letters) >= CAPITALS_MIN_LETTERS
                and sum(c.isupper() for c in letters) > CAPITALS_SHARE * len(letters))
    if "!!" in sentence or capitals:
        return 2
    return 1 if "!" in sentence else 0


def sample_rate(wav: bytes) -> int:
    """Read the sample rate from a wav's header."""
    with wave.open(io.BytesIO(wav), "rb") as opened:
        return opened.getframerate()


def wav_seconds(wav: bytes) -> float:
    """Read from a wav's header how long it lasts."""
    with wave.open(io.BytesIO(wav), "rb") as opened:
        return opened.getnframes() / opened.getframerate()


def convert_wav(source: Path | bytes, rate: int, start: float = 0.0, end: float | None = None) -> bytes:
    """Convert a sound to 16-bit mono at `rate` with ffmpeg, optionally cut to a stretch of it.

    Parameters
    ----------
    source : Path or bytes
        A wav file, or the bytes of one.
    rate : int
        The sample rate wanted.
    start, end : float, optional
        The stretch to keep, in seconds from the start of the sound.

    Raises
    ------
    subprocess.CalledProcessError
        If ffmpeg cannot read the sound.
    """
    command = ["ffmpeg", "-v", "error", "-i", "pipe:0" if isinstance(source, bytes) else str(source)]
    if start:
        command += ["-ss", f"{start:.3f}"]
    if end is not None:
        command += ["-to", f"{end:.3f}"]
    command += ["-ac", "1", "-ar", str(rate), "-f", "s16le", "pipe:1"]
    frames = subprocess.run(command, input=source if isinstance(source, bytes) else None,
                            capture_output=True, check=True).stdout
    return write_wav(frames, rate)


def is_loud(samples: array, start: int, step: int, threshold: float) -> bool:
    """Tell whether any of the `step` samples from `start` rises above `threshold`."""
    chunk = samples[start : start + step]
    return max(chunk) > threshold or -min(chunk) > threshold


def trim_silence(wav: bytes, keep_seconds: float = EDGE_SECONDS) -> bytes:
    """Cut the leading and trailing quiet off a 16-bit mono wav, bar `keep_seconds` at each end.

    Quiet is anything 40 dB below the clip's peak, judged in 10 ms steps. A
    wav of another format, or one that is silent throughout, is returned as it is.
    """
    sound = read_wav(wav)
    if not sound.is_plain:
        return wav
    samples = sound.samples
    step = sound.rate // STEPS_PER_SECOND
    threshold = peak(samples) / TRIM_PEAK_DIVISOR
    if threshold == 0:
        return wav

    def loud(i: int) -> bool:
        return is_loud(samples, i, step, threshold)

    steps = range(0, len(samples), step)
    keep = int(keep_seconds * sound.rate)
    start = max(0, next(filter(loud, steps)) - keep)
    end = min(len(samples), next(filter(loud, reversed(steps))) + step + keep)
    return write_wav(samples[start:end], sound.rate)


def count_pauses(wav: bytes, min_seconds: float = MIN_PAUSE_SECONDS) -> int:
    """Count how many times the speech in a 16-bit mono wav stops for `min_seconds` or more.

    A stop is a stretch at least 20 dB under the clip's peak, judged in 10 ms
    steps; quiet at the very start or end does not count. It is cheap enough
    to run on every sentence, and asked whether each typed comma got a pause
    it agrees with forced alignment about three times in four.
    """
    sound = read_wav(wav)
    if not sound.is_plain:
        return 0
    samples = sound.samples
    step = sound.rate // STEPS_PER_SECOND
    threshold = peak(samples) / PAUSE_PEAK_DIVISOR
    needed = round(min_seconds * STEPS_PER_SECOND)
    pauses, run, started = 0, 0, False
    for i in range(0, len(samples) - step + 1, step):
        if is_loud(samples, i, step, threshold):
            if started and run >= needed:
                pauses += 1
            run, started = 0, True
        else:
            run += 1
    return pauses


def end_of_speech(samples: array, rate: int) -> int:
    """Find the index just past the last 10 ms of `samples` that is within 20 dB of their peak.

    That is where the last word ends, near enough, when what follows it is an
    echo dying away.
    """
    step = rate // STEPS_PER_SECOND
    threshold = peak(samples) / PAUSE_PEAK_DIVISOR
    for i in range(len(samples) - len(samples) % step - step, -1, -step):
        if is_loud(samples, i, step, threshold):
            return i + step
    return len(samples)


def join_frames(parts: list[bytes], pause_seconds: float) -> bytes:
    """Join wavs that are not 16-bit end to end, with silence between them."""
    with wave.open(io.BytesIO(parts[0]), "rb") as opened:
        params = opened.getparams()
    frames = []
    for part in parts:
        with wave.open(io.BytesIO(part), "rb") as opened:
            frames.append(opened.readframes(opened.getnframes()))
    gap = bytes(int(pause_seconds * params.framerate) * params.nchannels * params.sampwidth)
    out = io.BytesIO()
    with wave.open(out, "wb") as opened:
        opened.setnchannels(params.nchannels)
        opened.setsampwidth(params.sampwidth)
        opened.setframerate(params.framerate)
        opened.writeframes(gap.join(frames))
    return out.getvalue()


def join_wavs(parts: list[bytes], pause_seconds: float, ringing: bool = False) -> bytes:
    """Join wavs of one format with `pause_seconds` of silence between them.

    Parameters
    ----------
    parts : list[bytes]
        The wavs, in the order they are to be heard.
    pause_seconds : float
        The silence between one part and the next.
    ringing : bool, optional
        For a voice recorded with an echo (Rem). His sentences end in up to a
        second of echo, of very uneven length, and in his recordings the next
        sentence starts while it is still dying away. So the pause is counted
        from where the speech itself ends (see `end_of_speech`), and the next
        part is mixed in over the tail.
    """
    if len(parts) == 1:
        return parts[0]
    first = read_wav(parts[0])
    if first.width != 2:
        return join_frames(parts, pause_seconds)
    ringing = ringing and first.channels == 1
    gap = int(pause_seconds * first.rate) * first.channels
    joined = array("h")
    speech_end = 0  # in `joined`, where the latest part's speech stops
    for n, part in enumerate(parts):
        samples = first.samples if n == 0 else read_wav(part).samples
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
            speech_end = start + end_of_speech(samples, first.rate)
    return write_wav(joined, first.rate, first.channels)


@dataclass
class Utterance:
    """A whole message as spoken, with what the chat page shows about how it was made.

    Attributes
    ----------
    typed, spoken : str
        The message as it was typed and as it was said.
    changes : list[tuple[str, str]]
        Each (typed, spoken) correction made on the way.
    source : {"replay", "tts"}
        Whether it is all original recordings or some of it was synthesised.
    clip_id : str
        The replayed clips, or the reference clips for synthesis, joined with " + ".
    clip_text : str
        What the first of those clips says.
    audio : bytes
        The wav.
    seconds : float
        The time spent producing the audio.
    """

    typed: str
    spoken: str
    changes: list[tuple[str, str]]
    source: Source
    clip_id: str
    clip_text: str
    audio: bytes
    seconds: float


@dataclass
class Piece:
    """One stretch of a message: a replayed recording, a laugh, or synthesised speech."""

    spoken: str
    changes: list[tuple[str, str]]
    source: Source
    clip_ids: list[str]
    clip_text: str
    audio: bytes


def words_of(text: str) -> list[str]:
    """List the words of a text in lower case, without punctuation."""
    return WORD_PATTERN.findall(text.lower())


class HeroVoice:
    """One hero's voice: their recordings, their reference clips and the way they are synthesised.

    Parameters
    ----------
    hero : str
        The hero's key in heroes.py, whose dataset must have been extracted.
    synthesise : Synthesiser
        Makes takes of a sentence in the voice of a reference clip.
    mood_references : bool, optional
        False uses the calm reference for every sentence, which is for testing.
    locate : Locator, optional
        Finds each letter in a take. Without it, words that should be bleeped
        are left out.

    Raises
    ------
    FileNotFoundError
        If the hero's dataset is missing.
    ValueError
        If a clip the hero's settings name is missing or of an unusable length.
    """

    def __init__(self, hero: str, synthesise: Synthesiser, mood_references: bool = True,
                 locate: Locator | None = None) -> None:
        self.hero: str = hero
        self.synthesiser: Synthesiser = synthesise
        self.locator: Locator | None = locate
        self.mood_references: bool = mood_references
        # heroes.py decides; what it leaves unset comes from the last
        # `dlv-eval --audition --apply`, if there was one.
        hero_config: dict[str, Any] = {
            **read_json(dataset_dir(hero) / "references.json", {}),
            **HEROES.get(hero, {}),
        }
        clips: list[Clip] = load_manifest(hero)
        # The hero's own vocabulary plus the game's common terms: hero names,
        # items, and words most heroes say.
        own_words = {w for c in clips for w in words_of(c["text"])}
        self.normaliser: ChatNormalizer = ChatNormalizer(own_words | load_game_terms())
        # Words that are this hero's own: game vocabulary that at most one
        # other hero ever says ("crumbum", "pruno"). Names the whole cast
        # uses ("Infernus") are not.
        cast = load_cast_counts()
        self.signature_words: set[str] = {
            w for w in self.normaliser.game_only & own_words
            if cast.get(w, 1) <= SIGNATURE_WORD_MAX_HEROES
        }

        self.lines: dict[str, list[Clip]] = {}
        for clip in clips:
            self.lines.setdefault(" ".join(words_of(clip["text"])), []).append(clip)

        document_frequency = Counter(w for c in clips for w in set(words_of(c["text"])))
        self.idf: dict[str, float] = {w: math.log(len(clips) / n) for w, n in document_frequency.items()}

        low, high = REFERENCE_SECONDS
        self.clips: dict[str, Clip] = {c["id"]: c for c in clips}
        # Lines recorded with an effect on the voice (The Doorman's ultimate
        # speeches echo): given one as a reference the synthesiser imitates
        # the echo and garbles the words.
        self.effect_marks: tuple[str, ...] = tuple(hero_config.get("effect_clips", ()))
        # Pings are flat by design, so they make poor delivery references.
        # Clips with a laugh or sigh in them say more than their transcript.
        self.candidates: list[Clip] = [
            c for c in clips
            if low <= c["duration_s"] <= high and c["category"] != "ping_2d"
            and not c.get("sound") and self.is_dry(c)
        ]
        # One reference per intensity level. Without a configured clip, take
        # the candidate whose measured arousal is nearest the level's target.
        self.level_references: list[Clip] = [
            self.reference(hero_config.get(key))
            or min(self.candidates, key=lambda c: abs((c["arousal"] or 0.0) - target))
            for key, target in zip(LEVEL_KEYS, LEVEL_AROUSAL)
        ]
        self.sentence_pause: float = hero_config.get("sentence_pause", SENTENCE_PAUSE_SECONDS)
        self.echo: bool = bool(hero_config.get("echo"))
        # Extra takes of a sentence with commas, to pick one that pauses at them.
        self.comma_retries: int = int(hero_config.get("comma_retries", 0))
        # How long the hero takes over a letter, from their recordings and the
        # speed they are synthesised at: the yardstick for a take's length.
        paces = [c["duration_s"] / n for c in clips
                 if (n := sum(ch.isalpha() for ch in c["text"])) >= PACE_MIN_LETTERS]
        self.letter_seconds: float = (
            (sorted(paces)[len(paces) // 2] if paces else DEFAULT_LETTER_SECONDS)
            / float(hero_config.get("speed", 1.0)))

        # A recorded laugh, if the hero has one configured: a wordless clip
        # from sounds.jsonl, optionally trimmed to (start, end) seconds.
        self.laugh_clip: Clip | None = None
        if hero_config.get("laugh"):
            sounds = load_sounds(hero)
            self.laugh_clip = sounds.get(hero_config["laugh"]) or next(
                (c for c in clips if c["id"] == hero_config["laugh"]), None)
            if self.laugh_clip is None:
                raise ValueError(f"{hero}: laugh clip '{hero_config['laugh']}' is not in the dataset")
        self.laugh_trim: tuple[float, float | None] = hero_config.get("laugh_trim", (0.0, None))

    def is_dry(self, clip: Clip) -> bool:
        """Tell whether a clip was recorded without a voice effect (heroes.py `effect_clips`)."""
        return not any(mark in clip["id"] for mark in self.effect_marks)

    def reference(self, named: str | list[str] | tuple[str, ...] | None) -> Clip | None:
        """Find the reference clip a hero's settings name: one clip id, or several to be joined.

        A hero's most forceful lines are often short shouts, under the three
        seconds a reference needs. Several of them played back to back make a
        reference that is long enough and still all shout; the joined wav is
        kept in the dataset's `references` folder.

        Raises
        ------
        ValueError
            If the joined clips are too short or too long together to be a reference.
        """
        if not named:
            return None
        if isinstance(named, str):
            return next((c for c in self.candidates if c["id"] == named), None)
        parts = [self.clips[i] for i in named]
        seconds = sum(c["duration_s"] for c in parts) + JOINED_GAP_SECONDS * (len(parts) - 1)
        if not REFERENCE_SECONDS[0] <= seconds <= REFERENCE_SECONDS[1]:
            raise ValueError(f"{self.hero}: joined reference {'+'.join(named)} is {seconds:.1f} s; "
                             f"it must be {REFERENCE_SECONDS[0]}-{REFERENCE_SECONDS[1]} s")
        wav = dataset_dir(self.hero) / "references" / ("+".join(named) + ".wav")
        if not wav.is_file():
            wav.parent.mkdir(exist_ok=True)
            wav.write_bytes(join_wavs([c["wav"].read_bytes() for c in parts], JOINED_GAP_SECONDS))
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
        """Speak a whole typed message as one wav; a `seed` of -1 means a random take."""
        start = time.perf_counter()
        pieces = [self.laugh_piece() if laugh else self.speak_words(text, seed)
                  for text, laugh in self.cut_at_laughs(typed)]
        audio = pieces[0].audio
        if len(pieces) > 1:
            # Recordings are 44.1 kHz and synthesis is not; join at the rate of
            # the synthesised speech, or of the first piece if nothing was.
            rate = sample_rate(next((p.audio for p in pieces if p.source == "tts"), audio))
            audio = join_wavs(
                [p.audio if sample_rate(p.audio) == rate else convert_wav(p.audio, rate)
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
        """Yield what `say` would speak, as wavs to play in turn with `sentence_pause` between.

        Each is handed over as soon as it is ready: a recording at once, a
        synthesised sentence when it is made. They are not all of one sample
        rate (recordings are 44.1 kHz).

        A voice recorded with an echo (Rem) comes a whole stretch of words at
        a time: its sentences are laid over each other's tails, which cannot
        be done to a sentence that is already playing.
        """
        for text, laugh in self.cut_at_laughs(typed):
            if laugh:
                yield self.laugh_piece().audio
                continue
            spoken = self.normaliser(text).text
            recorded = self.recording_of(spoken)
            if recorded:
                yield recorded["wav"].read_bytes()
            elif self.echo:
                yield self.synthesise(spoken, seed)[0]
            else:
                for audio, _ in self.sentences(spoken, seed):
                    yield audio

    def cut_at_laughs(self, typed: str) -> list[tuple[str, bool]]:
        """Cut a message into stretches of (text, whether it is a laugh to play from the recording).

        A hero with a recorded laugh plays it wherever the message laughs,
        and the words around it are spoken as separate pieces. Once per
        message: the laugh can be long.
        """
        cut = split_laughs(typed) if self.laugh_clip else []
        if not any(laugh for _, laugh in cut):
            return [(typed, False)]
        stretches, laughed = [], False
        for text, laugh in cut:
            if not laugh or not laughed:
                stretches.append((text, laugh))
            laughed = laughed or laugh
        return stretches

    def recording_of(self, spoken: str) -> Clip | None:
        """Pick a recording of the hero saying exactly this, if there is one (some lines have several)."""
        if bleep.unmarked(spoken) != spoken:
            return None
        recorded = self.lines.get(" ".join(words_of(spoken)))
        return random.choice(recorded) if recorded else None

    def speak_words(self, typed: str, seed: int) -> Piece:
        """Speak words: the original recording if the hero has this very line, else synthesis."""
        corrected = self.normaliser(typed)
        spoken = corrected.text

        clip = self.recording_of(spoken)
        if clip:
            return Piece(clip["text"], corrected.changes, "replay", [clip["id"]],
                         clip["text"], clip["wav"].read_bytes())

        audio, clips = self.synthesise(spoken, seed)
        return Piece(bleep.shown(speakable(spoken)), corrected.changes, "tts", [c["id"] for c in clips],
                     clips[0]["text"], audio)

    def laugh_piece(self) -> Piece:
        """Give the hero's recorded laugh, cut to `laugh_trim` if the hero has one set."""
        clip = self.laugh_clip
        audio = clip["wav"].read_bytes()
        start, end = self.laugh_trim
        if start or end is not None:
            audio = convert_wav(audio, sample_rate(audio), start, end)
        return Piece("(laughs)", [], "laugh", [clip["id"]], f"<{clip.get('sound', 'laughs')}>", audio)

    def synthesise(self, text: str, seed: int = -1) -> tuple[bytes, list[Clip]]:
        """Synthesise `text` as it stands, with no spelling fixes and no replay.

        One sentence at a time: the hero's clips are almost all single
        sentences, so given several the model tends to stop at the first full
        stop and drop or cram the rest. Each sentence is trimmed of its own
        quiet, and the hero's `sentence_pause` goes in between.

        Returns
        -------
        tuple[bytes, list[Clip]]
            The wav, and the reference clip used for each sentence.
        """
        parts, clips = zip(*self.sentences(text, seed))
        return join_wavs(list(parts), self.sentence_pause, ringing=self.echo), list(clips)

    def sentences(self, text: str, seed: int = -1) -> Iterator[tuple[bytes, Clip]]:
        """Yield `text` a sentence at a time, each as soon as it is made: (wav, reference clip used)."""
        for raw in split_sentences(text):
            # Intensity is read before clean-up, which folds "!!" and capitals
            # into a single "!".
            level = intensity(raw) if self.mood_references else 0
            sentence = speakable(raw)
            clip = self.pick_reference(sentence, level)
            if bleep.unmarked(sentence) == sentence:
                yield self.make_sentence(sentence, clip, seed), clip
            else:
                yield self.bleeped_sentence(sentence, clip, seed), clip

    def bleeped_sentence(self, sentence: str, clip: Clip, seed: int) -> bytes:
        """Make one sentence that has words marked for a bleep (bleep.py).

        The words under the bleep are never played uncovered: if they cannot
        be found in the sound, the sentence is said without them.
        """
        text = bleep.unmarked(sentence)
        shortest, longest = self.plausible_seconds(text)
        try:
            if self.locator is not None:
                takes = [trim_silence(take) for take in self.synthesiser(
                    text, clip["wav"], clip["tts_text"], seed, BLEEP_TAKES, longest + CUT_OFF_SECONDS)]
                takes = [take for take in takes if shortest <= wav_seconds(take) <= longest]
                if takes:
                    return bleep.cover(takes, sentence, self.locator(takes, text))
        except (ValueError, RuntimeError) as error:
            print(f"[bleep] not placed: {error}", flush=True)
        rest = bleep.without_marked(sentence)
        return self.make_sentence(rest, clip, seed) if re.search("[A-Za-z]", rest) else bleep.tone()

    def make_sentence(self, sentence: str, clip: Clip, seed: int) -> bytes:
        """Make one sentence, trimmed of its own quiet, choosing among takes.

        The model sometimes runs straight through a comma: with
        `comma_retries`, a sentence with commas is made that many extra times
        (all together, in little more time than once), and the first take
        with the most pauses is kept. Now and then a take runs away, with
        seconds of noise before the words, or stops after a word or two: a
        take far longer or shorter than the sentence could be is thrown out,
        and if none is left the sentence is made again.
        """
        commas = sentence.count(",")
        takes = 1 + (self.comma_retries if commas else 0)
        shortest, longest = self.plausible_seconds(sentence)
        spare = b""
        for attempt in range(1 + IMPLAUSIBLE_RETRIES):
            take_seed = seed if seed < 0 else seed + RETRY_SEED_STEP * attempt
            best, most = b"", -1
            for audio in self.synthesiser(sentence, clip["wav"], clip["tts_text"], take_seed, takes,
                                          longest + CUT_OFF_SECONDS):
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

    def plausible_seconds(self, sentence: str) -> tuple[float, float]:
        """Give the shortest and longest, in seconds, that a take of `sentence` can really be.

        The yardstick is what the hero's own recordings take per letter, with
        an allowance for each comma; the factors are in synthesis.yaml.
        """
        # Digits counted as the words they are said as: "679" is not nothing.
        letters = sum(c.isalpha() for c in spell_numbers(sentence))
        usual = letters * self.letter_seconds + COMMA_SECONDS * sentence.count(",")
        return SHORTEST_FACTOR * usual, LONGEST_EXTRA_SECONDS + LONGEST_FACTOR * usual

    def pick_reference(self, sentence: str, level: Level = 0) -> Clip:
        """Pick the clip whose delivery the synthesis should imitate.

        GPT-SoVITS copies the reference's energy as much as its voice, so the
        clip is chosen for the sentence's intensity level (see `intensity`).

        The hero's own words ("crumbum") override that: a clip in which the
        hero says the same word shows the model how he really says it. Among
        such clips the one closest to the wanted intensity wins. Ordinary
        words, and game words the whole cast shares ("Infernus"), never steer
        the choice, so the delivery tuned on the level references holds.
        """
        mood = self.level_references[level]
        signature = set(words_of(sentence)) & self.signature_words
        if not signature:
            return mood
        wanted = mood["arousal"] or 0.0

        def score(clip: Clip) -> float:
            return sum(self.idf[w] for w in signature & set(words_of(clip["text"])))

        best = max(self.candidates, key=lambda c: (
            score(c),
            -abs((c["arousal"] or 0.0) - wanted),
            -abs(c["duration_s"] - PREFERRED_REFERENCE_SECONDS),
        ))
        return best if score(best) > 0 else mood

"""Words the chat has starred out ("what the **** are you doing"), spoken with a bleep.

The word is guessed, the hero says the whole sentence with it, and the middle
of the word is replaced by a tone, so that its first and last sounds are heard:
F-bleep-K. The whole sentence is made in one go because a hole filled
afterwards would not carry its melody.

`mark` puts the guess into the text with a mark in front of it, and the mark
travels with the word until the sentence is made. `cover` then replaces the
sound. Nothing in between should have to know that the word is special.

The stars may hide a slur as well as a swear. So a word is only ever guessed
from the fixed list in config/bleep.yaml, which has none, and only where its
neighbours call for it. Anything else is bleeped from end to end, over a
harmless word.

Which words the game stars is Steam's doing, and Steam keeps its list on the
player's disk (`paths.steam_filter_lists`). A run of nothing but stars is only
guessed to be a word that list stars: by default it leaves "shit" and "ass"
standing, so four stars are not "shit".
"""

from __future__ import annotations

import functools
import gzip
import itertools
import math
import operator
import re
from array import array
from collections.abc import Iterable
from typing import Any, NamedTuple

from . import config, paths
from .audio import read_wav, write_wav

SETTINGS: dict[str, Any] = config.load("bleep")

# In front of a word to bleep: its middle, or all of it. Private-use characters
# that no keyboard types and no rule for text looks at.
MIDDLE: str = "\ue000"
WHOLE: str = "\ue001"
MARKS: str = MIDDLE + WHOLE

UNKNOWN_WORD: str = SETTINGS["unknown_word"]
SWEARS: tuple[str, ...] = config.words(SETTINGS["swears"])
# Each swear without its brackets, with where its bleeped part begins and ends.
COVERED: dict[str, tuple[int, int]] = {
    re.sub(r"[\[\]]", "", swear): (swear.index("["), swear.index("]") - 1) for swear in SWEARS}
STARRED_BY_DEFAULT: tuple[str, ...] = tuple(SETTINGS["starred_by_default"])


def starred_among(patterns: Iterable[str]) -> frozenset[str]:
    """The swears of the list here that a filter with these patterns stars out."""
    compiled: list[re.Pattern[str]] = []
    for pattern in patterns:
        try:
            compiled.append(re.compile(pattern, re.IGNORECASE))
        except re.error:  # not written for Python: none of ours, then
            pass
    return frozenset(word for word in COVERED if any(pattern.fullmatch(word) for pattern in compiled))


def filter_patterns() -> tuple[list[str], str]:
    """The patterns of what the chat stars out, and a description of where they are from."""
    patterns: list[str] = []
    read: list[str] = []
    for path in paths.steam_filter_lists("profanity"):
        try:
            raw = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
        except (OSError, EOFError):
            continue
        patterns += [line.strip() for line in raw.decode("utf-8-sig", errors="replace").splitlines() if line.strip()]
        read.append(str(path))
    if patterns:
        return list(dict.fromkeys(patterns)), ", ".join(read)
    return list(STARRED_BY_DEFAULT), "Steam's list was not found: the words it stars by default"


@functools.cache
def hidden_swears() -> frozenset[str]:
    """The swears a run of stars can stand for. Read once: Steam changes its list a few times a year."""
    return starred_among(filter_patterns()[0])


# Guesses for a word that is nothing but stars, by their number and what stands
# around it: the first pattern that fits, with `_` for the starred word. It
# names the likeliest words first, and the first that the chat stars is the
# guess. None, or no such word: leave it unknown, because a slur fits there
# just as well.
QUESTION_WORD: str = r"(?:what|who|why|where|when|how|which)"
BEING: str = (r"is|are|am|was|were|be|been|i'm|im|we're|you're|youre|ur|he's|hes|she's|it's|its|they're|that's|thats|"
              r"get|got|getting")
GUESSES: dict[int, list[tuple[str, str | None]]] = {
    3: [(r"\b(?:my|your|ur|his|her|their|our|lazy|dumb|big|bad) _", "ass")],
    4: [
        (rf"\b{QUESTION_WORD} (?:in )?the _", "fuck"),
        (r"\b(?:get|shut|back|hurry|calm|go|stay|leave) (?:\w+ )?the _", "fuck"),
        (r"\bthe _ (?:up|out|off|down|is|are|was|were|am|do|does|did|you|u|r|he|she|it|they|we|i)\b", "fuck"),
        (r"\bas _", "fuck"),
        (r"\b(?:give|gives|gave|giving) (?:a|no|two|zero) _", "fuck shit"),
        (r"\b(?:holy|oh|ah|aw) _", "shit fuck"),
        (r"\b(?:of|crazy|tough|talk|talking|talks|eat|bull|no) _", "shit"),
        (r"_ (?:you|u|ya|yall|y'all|off|up|me|him|her|them|it|that|this|yeah|yes|yea|no|my|your|the|around|with|"
         r"all|everyone|everything|sake|these|those|ur)\b", "fuck"),
        (r"\b(?:a|an|you|u|stupid|dumb|little|fat|ugly|these|those|ya) _", None),
        (r"\b(?:this|that|the|some|such|same|any|your|our|my|their|all|so|for|do|doing|like|good|bad|as|and|"
         rf"more|weird|real|{BEING}) _", "shit"),
        (r"^_$", "fuck"),
        (r"^_ ", "shit fuck"),
    ],
    5: [(r"\bson of a _", "bitch"),
        (r"\b(?:give|gives|gave|giving) (?:no|two|zero|any) _", "fucks"),
        (r"\b(?:no|zero) _ given\b", "fucks")],
    6: [(rf"\b(?:{BEING}|so|totally|completely|absolutely|all|actually|just) _(?: (?:up|over|now|here|if|when)\b|$)", "fucked"),
        (r"_ (?:up|over)\b", "fucked")],
    7: [(r"\ban _", "asshole"),
        (r"\b(?:you|these|those|the|u) _ (?:are|r|can't|cant|need|should|suck|have|is|never|always|all|and)\b", None),
        (r"_ [a-z]", "fucking")],
    8: [(r"\b(?:a|an|you|u|stupid|dumb|these|those) _", None),
        (r"\b(?:this|that|such|total|complete|absolute|utter|pure|what|calling|call|more|of|some|the|"
         rf"{BEING}) _", "bullshit"),
        (r"^_$", "bullshit")],
    11: [(r"\b(?:what a|such a|total|complete|absolute|utter) _", "clusterfuck")],
    12: [(r"_", "motherfucker")],
    13: [(r"_ [a-z]", "motherfucking"), (r"_", "motherfuckers")],
}

# A run of letters and stars: two stars together anywhere, or one between letters.
# No swear has two letters, and a longer run than any swear is decoration.
STARRED_WORD: re.Pattern[str] = re.compile(
    r"(?<![\w*])(?=[A-Za-z*]*(?:\*\*|[A-Za-z]\*[A-Za-z]))[A-Za-z*]{3,14}(?![\w*])")
# What the guessing rules see of the text around a starred word.
CONTEXT_WORD: re.Pattern[str] = re.compile(r"[a-z]+(?:'[a-z]+)*|_|[.!?]")


def guess(starred: str, before: str = "", after: str = "") -> str | None:
    """The swear behind `starred`, or None where nothing says which it is.

    Parameters
    ----------
    starred : str
        The word as the chat shows it: all stars, or stars with some letters.
    before, after : str
        The rest of the message on either side of it.
    """
    starred = starred.lower()
    if starred.strip("*"):  # some letters are left to go by ("f**k", "****ing"): the player typed the stars
        shape = re.compile(starred.replace("*", "[a-z]"))
        return next((word for word in COVERED if shape.fullmatch(word)), None)
    around = [" ".join(CONTEXT_WORD.findall(part.lower())) for part in (before, after)]
    # Only this sentence's words count.
    context = f"{re.split(r'[.!?]', around[0])[-1].strip()} _ {re.split(r'[.!?]', around[1])[0].strip()}".strip()
    for pattern, words in GUESSES.get(len(starred), []):
        if re.search(pattern, context):
            return next((word for word in (words or "").split() if word in hidden_swears()), None)
    return None


def has_starred(text: str) -> bool:
    """Whether `text` holds a word that was starred out."""
    return STARRED_WORD.search(text) is not None


def mark(text: str) -> str:
    """`text` with every starred-out word replaced by a guess, marked for `cover`."""
    if "*" not in text:
        return text
    letters = [c for c in STARRED_WORD.sub("", text) if c.isalpha()]
    shouted = len(letters) > 1 and all(c.isupper() for c in letters)

    def filled(match: re.Match[str]) -> str:
        starred = match.group()
        inside = starred.strip("*")
        if starred.startswith("*") and starred.endswith("*") and inside.isalpha():
            return inside  # "**help**": stars around a word, for stress
        word = guess(starred, text[: match.start()], text[match.end():])
        said = word or UNKNOWN_WORD
        return (MIDDLE if word else WHOLE) + (said.upper() if shouted else said)

    return STARRED_WORD.sub(filled, text)


def shown(text: str) -> str:
    """Marked text as it may be shown: the bleeped part as stars."""
    def starred(match: re.Match[str]) -> str:
        word = match.group(2)
        if match.group(1) == WHOLE or word.lower() not in COVERED:
            return "*" * len(word)
        start, end = COVERED[word.lower()]
        return word[:start] + "*" * (end - start) + word[end:]
    return re.sub(rf"([{MARKS}])([A-Za-z]+)", starred, text)


def unmarked(text: str) -> str:
    """`text` without its marks, so that the guessed words stand as plain words."""
    return text.translate({ord(c): None for c in MARKS})


def without_marked(text: str) -> str:
    """`text` with the marked words left out, for when they cannot be covered."""
    return re.sub(r"\s+([,.!?])", r"\1", re.sub(rf"\s*[{MARKS}][A-Za-z]+(?:'[a-z]+)?", "", text)).strip(" ,")


# --- the sound ---------------------------------------------------------------
# Tuned by ear; the reason for each value is beside it in config/bleep.yaml.

TONE_HZ: float = SETTINGS["tone"]["hz"]
TONE_SECONDS: float = SETTINGS["tone"]["least_seconds"]
TONE_LEVEL: float = SETTINGS["tone"]["level"]
FADE_SECONDS: float = SETTINGS["tone"]["fade_seconds"]
MOST_PEAK: float = SETTINGS["tone"]["most_peak"]
ALONE_RATE: int = SETTINGS["tone"]["alone_rate_hz"]
ALONE_STRENGTH: float = SETTINGS["tone"]["alone_strength"]
BESIDE_SECONDS: float = SETTINGS["beside"]["seconds"]
CLEAR_DB: float = SETTINGS["beside"]["clear_db"]
MOST_GAIN: float = SETTINGS["beside"]["most_gain"]
MARGIN_SECONDS: float = SETTINGS["beside"]["margin_seconds"]
LOW_PASS_HZ: float = SETTINGS["edge"]["low_pass_hz"]
EDGE_REACH_SECONDS: float = SETTINGS["edge"]["reach_seconds"]
LOUD_LETTERS: frozenset[str] = frozenset("aeiouylmnrw")  # voiced, with their strength in the low notes

# One letter with the seconds at which it was recognised to begin and end. The
# engine's server sends these (scripts/gsv_api.py), so the shape is fixed.
Letter = tuple[str, float, float]


class Beside(NamedTuple):
    """A piece of speech left standing next to a tone, and how clear it is."""

    begin: int
    end: int
    far: int  # which of the two ends is away from the tone: -1 the beginning, 1 the end
    level: float  # its hiss against the strength of the tone, in decibels


def low_energy(samples: array, rate: int, step: int) -> list[float]:
    """Strength in the low notes in decibels, every `step` samples: high in vowels, low in f, s, k and t."""
    share = 1 - math.exp(-2 * math.pi * LOW_PASS_HZ / rate)
    one = two = 0.0
    low: list[float] = []
    for sample in samples:
        one += share * (sample - one)
        two += share * (one - two)
        low.append(two)
    return [10 * math.log10(math.sumprod(piece, piece) / step + 1.0) for piece in (
        low[i: i + step] for i in range(0, len(low) - step + 1, step))]


def edge(samples: array, rate: int, left: Letter, right: Letter) -> float:
    """Where the sound of `left` gives way to that of `right`, in seconds."""
    middle = (left[2] + right[1]) / 2
    rises = (right[0] in LOUD_LETTERS) - (left[0] in LOUD_LETTERS)
    if not rises:
        return middle
    step = rate // 200  # 5 ms
    first = max(0, int((left[1] - EDGE_REACH_SECONDS) * rate))
    energy = low_energy(samples[first: int((right[2] + EDGE_REACH_SECONDS) * rate)], rate, step)
    steepest, where = 0.0, middle
    for i in range(2, len(energy) - 1):
        change = rises * (energy[i] + energy[i + 1] - energy[i - 1] - energy[i - 2])
        if change > steepest:
            steepest, where = change, (first + i * step) / rate
    return where


@functools.cache
def tone_period(rate: int) -> list[float]:
    """The tone at full strength, for as long as it takes to repeat itself."""
    length = rate // math.gcd(rate, int(TONE_HZ))
    return [math.sin(2 * math.pi * TONE_HZ * i / rate) for i in range(length)]


def tone_samples(seconds: float, rate: int, strength: float) -> array:
    """The tone as samples, faded in and out, as loud as speech of this root mean square `strength`."""
    count, fade = int(seconds * rate), max(1, int(FADE_SECONDS * rate))
    peak = min(MOST_PEAK, strength * math.sqrt(2))
    return array("h", [
        int(peak * min(1.0, i / fade, (count - 1 - i) / fade) * value)
        for i, value in zip(range(count), itertools.cycle(tone_period(rate)))])


def tone(rate: int = ALONE_RATE, strength: float = ALONE_STRENGTH) -> bytes:
    """A bleep by itself, as a wav, for a starred word that could not be found in the sound."""
    return write_wav(tone_samples(TONE_SECONDS, rate, strength), rate)


def hiss(samples: array, rate: int) -> float:
    """The strongest 10 ms of `samples` in the high notes, where f, s, k and t are."""
    step, best = rate // 100, 0
    changes = list(map(operator.sub, samples[1:], samples))
    for i in range(0, len(samples) - step, step // 2):
        piece = changes[i: i + step - 1]
        best = max(best, math.sumprod(piece, piece))
    return math.sqrt(best / step)


def speech_strength(samples: array, rate: int) -> float:
    """The root mean square of the louder half of `samples`, in 20 ms pieces: the speech without its pauses."""
    step = rate // 50
    values = samples.tolist()
    pieces = sorted(math.sumprod(piece, piece) / step for piece in (
        values[i: i + step] for i in range(0, len(values) - step + 1, step)))
    louder = pieces[len(pieces) // 2:]
    return math.sqrt(sum(louder) / len(louder)) if louder else 0.0


class Plan:
    """Where the bleeps go in one take of a sentence, and how clear the sounds beside them are.

    Parameters
    ----------
    wav : bytes
        The take, as a 16-bit mono wav.
    text : str
        The sentence it speaks, with its marks.
    words : list[list[Letter]]
        Where each letter of each word of the text was found in the take.

    Raises
    ------
    ValueError
        If the text and the sound do not have the same number of words.
    """

    def __init__(self, wav: bytes, text: str, words: list[list[Letter]]) -> None:
        take = read_wav(wav)
        rate, samples = take.rate, take.samples
        self.rate: int = rate
        self.samples: array = samples
        spoken = re.findall(rf"[{MARKS}]?[a-z']+", text.lower())
        if len(spoken) != len(words):
            raise ValueError(f"{len(spoken)} words in the text, {len(words)} in the sound")
        ends: tuple[Letter, Letter] = ("", 0.0, 0.0), ("", len(samples) / rate, len(samples) / rate)
        self.strength: float = speech_strength(samples, rate) * TONE_LEVEL
        beside = int(BESIDE_SECONDS * rate)
        self.cuts: list[tuple[int, int]] = []
        self.kept: list[Beside] = []
        done = 0
        for n, word in enumerate(spoken):
            if word[0] not in MARKS:
                continue
            letters = words[n]
            base = word[1:].split("'")[0]
            first, last = COVERED.get(base, (0, len(base))) if word[0] == MIDDLE else (0, len(base))
            before = words[n - 1][-1] if n and words[n - 1] else ends[0]
            after = words[n + 1][0] if n + 1 < len(words) and words[n + 1] else ends[1]
            left = edge(samples, rate, letters[first - 1], letters[first]) if first else (before[2] + letters[0][1]) / 2
            right = (edge(samples, rate, letters[last - 1], letters[last]) if last < len(letters)
                     else (letters[-1][2] + after[1]) / 2)
            start = max(done, int((left - MARGIN_SECONDS) * rate))
            stop = min(len(samples), max(start, int((right + MARGIN_SECONDS) * rate)))
            # (is there a sound to keep here?, where it begins and ends, the end away from the tone)
            for kept, begin, end, far in ((first > 0, max(done, start - beside), start, -1),
                                          (last < len(letters), stop, min(len(samples), stop + beside), 1)):
                if kept:
                    level = 20 * math.log10((hiss(samples[begin:end], rate) + 1) / (self.strength + 1))
                    self.kept.append(Beside(begin, end, far, level))
            self.cuts.append((start, stop))
            done = stop
        self.clarity: float = min((piece.level for piece in self.kept), default=0.0)

    def sound(self) -> bytes:
        """The take as a wav, with a tone over each marked word and the faint sounds beside it made louder."""
        samples, rate, fade = self.samples, self.rate, max(1, int(FADE_SECONDS * self.rate))
        for begin, end, far, level in self.kept:
            gain = min(MOST_GAIN, 10 ** ((CLEAR_DB - level) / 20))
            if gain > 1:
                for i in range(begin, end):
                    near = (end - i if far > 0 else i - begin) / (end - begin)  # 1 at the tone, 0 at the far end
                    louder = samples[i] * (1 + (gain - 1) * min(1.0, 3 * near))
                    samples[i] = max(-32768, min(32767, int(louder)))
        out, done = array("h"), 0
        for start, stop in self.cuts:
            piece = samples[done:start]
            for i in range(min(fade, len(piece))):  # no click where the speech breaks off ...
                piece[-1 - i] = int(piece[-1 - i] * i / fade)
            out.extend(piece)
            out.extend(tone_samples(max(TONE_SECONDS, (stop - start) / rate), rate, self.strength))
            for i in range(min(fade, len(samples) - stop)):  # ... nor where it goes on
                samples[stop + i] = int(samples[stop + i] * i / fade)
            done = stop
        out.extend(samples[done:])
        return write_wav(out, rate)


def cover(takes: list[bytes], text: str, found: list[list[list[Letter]]]) -> bytes:
    """The clearest of `takes` (16-bit mono wavs of marked `text`), with its marked words bleeped.

    The clearest is the one in which the fainter of the sounds left standing
    beside the bleeps is the strongest against the speech.

    Parameters
    ----------
    found : list[list[list[Letter]]]
        For each take, where each letter of each word of the text is.

    Raises
    ------
    ValueError
        If a take does not have the words of the text.
    """
    return max((Plan(wav, text, words) for wav, words in zip(takes, found)), key=lambda plan: plan.clarity).sound()


if __name__ == "__main__":  # python -m deadlock_voice.bleep: what the chat stars here
    patterns, source = filter_patterns()
    print(f"{len(patterns)} patterns ({source})")
    print("Guessed behind stars:", ", ".join(sorted(hidden_swears(), key=list(COVERED).index)) or "nothing")
    print("Never starred, so never guessed there:", ", ".join(word for word in COVERED if word not in hidden_swears()))

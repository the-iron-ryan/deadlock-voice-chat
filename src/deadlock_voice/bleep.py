"""Words the chat has starred out ("what the **** are you doing"), spoken with a bleep.

The word is guessed, the hero says the whole sentence with it, and the middle
of the word is replaced by a tone, so that its first and last sounds are heard:
F-bleep-K. The whole sentence is made in one go because a hole filled
afterwards would not carry its melody.

`mark` puts the guess into the text with a mark in front of it, and the mark
travels with the word until the sentence is made. `cover` then replaces the
sound. Nothing in between should have to know that the word is special.

The stars may hide a slur as well as a swear. So a word is only ever guessed
from the fixed list here, which has none, and only where its neighbours call
for it. Anything else is bleeped from end to end, over a harmless word.

Which words the game stars is Steam's doing, and Steam keeps its list on the
player's disk (`paths.steam_filter_lists`). A run of nothing but stars is only
guessed to be a word that list stars: by default it leaves "shit" and "ass"
standing, so four stars are not "shit".
"""

from __future__ import annotations

import functools
import gzip
import io
import itertools
import math
import operator
import re
import wave
from array import array
from collections.abc import Iterable

from . import paths

# In front of a word to bleep: its middle, or all of it. Characters that no
# keyboard types and no rule for text looks at.
MIDDLE, WHOLE = "", ""
MARKS = MIDDLE + WHOLE
# What the hero says under a bleep that covers the whole word.
_UNKNOWN = "beep"

# The swears, with the part that is bleeped in brackets. The cuts are put where
# the sound changes most, from a voiced sound to an unvoiced one or back: those
# are the places that can be found exactly. Likelier words come first.
_SWEARS = [
    "f[u]ck", "sh[i]t", "f[uck]ing", "b[i]tch", "[a]ss", "a[ss]hole", "d[i]ck", "bullsh[i]t", "c[un]t", "p[u]ssy",
    "c[o]ck", "f[u]cked", "f[u]cker", "f[u]ckers", "f[u]cks", "f[u]ckin", "sh[i]tty", "sh[i]ts", "sh[i]tter",
    "b[i]tches", "b[i]tching", "a[ss]holes", "d[i]cks", "d[i]ckhead", "d[i]ckheads", "dumb[a]ss", "c[un]ts",
    "motherf[u]cker", "motherf[u]ckers", "motherf[uck]ing", "cr[a]p", "d[a]mn", "p[i]ss", "p[i]ssed",
    "c[o]cks", "c[o]cked", "c[o]cksucker", "c[o]cksuckers", "c[u]m", "c[u]ms", "c[umm]ing",
    "f[u]ckhead", "f[u]ckface", "f[u]ckwit", "f[u]ckboy", "f[u]ckup", "f[u]ckery", "clusterf[u]ck",
]
_COVERED = {re.sub(r"[\[\]]", "", s): (s.index("["), s.index("]") - 1) for s in _SWEARS}

# What Steam stars where its own list cannot be found: the words that list
# has by default, in my own patterns. Every one is matched against a whole word.
_STARRED_BY_DEFAULT = (r"\w*fu?c?k\w*", r"cock(s|ed)?", r"cocksuck\w*", r"cunt\w*", r"cum(s|ming)?")


def starred_among(patterns: Iterable[str]) -> frozenset[str]:
    """The swears of the list here that a filter with these patterns stars out."""
    compiled = []
    for pattern in patterns:
        try:
            compiled.append(re.compile(pattern, re.IGNORECASE))
        except re.error:  # not written for Python: none of ours, then
            pass
    return frozenset(word for word in _COVERED if any(pattern.fullmatch(word) for pattern in compiled))


def filter_patterns() -> tuple[list[str], str]:
    """The patterns of what the chat stars out, and where they are from."""
    patterns, read = [], []
    for path in paths.steam_filter_lists("profanity"):
        try:
            raw = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
        except (OSError, EOFError):
            continue
        patterns += [line.strip() for line in raw.decode("utf-8-sig", errors="replace").splitlines() if line.strip()]
        read.append(str(path))
    if patterns:
        return list(dict.fromkeys(patterns)), ", ".join(read)
    return list(_STARRED_BY_DEFAULT), "Steam's list was not found: the words it stars by default"


@functools.cache
def _hidden() -> frozenset[str]:
    """The swears a run of stars can stand for. Read once: Steam changes its list a few times a year."""
    return starred_among(filter_patterns()[0])


# Guesses for a word that is nothing but stars, by their number and what stands
# around it: the first pattern that fits, with `_` for the starred word. It
# names the likeliest words first, and the first that the chat stars is the
# guess. None, or no such word: leave it unknown, because a slur fits there
# just as well.
_ASKING = r"(?:what|who|why|where|when|how|which)"
_IS = r"(?:is|are|am|was|were|be|been|i'm|im|we're|you're|youre|ur|he's|hes|she's|it's|its|they're|that's|thats|get|got|getting)"
_GUESSES: dict[int, list[tuple[str, str | None]]] = {
    3: [(r"\b(?:my|your|ur|his|her|their|our|lazy|dumb|big|bad) _", "ass")],
    4: [
        (rf"\b{_ASKING} (?:in )?the _", "fuck"),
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
         rf"more|weird|real|{_IS[3:-1]}) _", "shit"),
        (r"^_$", "fuck"),
        (r"^_ ", "shit fuck"),
    ],
    5: [(r"\bson of a _", "bitch"),
        (r"\b(?:give|gives|gave|giving) (?:no|two|zero|any) _", "fucks"),
        (r"\b(?:no|zero) _ given\b", "fucks")],
    6: [(rf"\b(?:{_IS[3:-1]}|so|totally|completely|absolutely|all|actually|just) _(?: (?:up|over|now|here|if|when)\b|$)", "fucked"),
        (r"_ (?:up|over)\b", "fucked")],
    7: [(r"\ban _", "asshole"),
        (r"\b(?:you|these|those|the|u) _ (?:are|r|can't|cant|need|should|suck|have|is|never|always|all|and)\b", None),
        (r"_ [a-z]", "fucking")],
    8: [(r"\b(?:a|an|you|u|stupid|dumb|these|those) _", None),
        (r"\b(?:this|that|such|total|complete|absolute|utter|pure|what|calling|call|more|of|some|the|"
         rf"{_IS[3:-1]}) _", "bullshit"),
        (r"^_$", "bullshit")],
    11: [(r"\b(?:what a|such a|total|complete|absolute|utter) _", "clusterfuck")],
    12: [(r"_", "motherfucker")],
    13: [(r"_ [a-z]", "motherfucking"), (r"_", "motherfuckers")],
}

# A run of letters and stars: two stars together anywhere, or one between letters.
# No swear has two letters, and a longer run than any swear is decoration.
_STARRED = re.compile(r"(?<![\w*])(?=[A-Za-z*]*(?:\*\*|[A-Za-z]\*[A-Za-z]))[A-Za-z*]{3,14}(?![\w*])")
_CONTEXT = re.compile(r"[a-z]+(?:'[a-z]+)*|_|[.!?]")


def guess(starred: str, before: str = "", after: str = "") -> str | None:
    """The swear behind `starred`, or None where nothing says which it is."""
    starred = starred.lower()
    if starred.strip("*"):  # some letters are there to go by: "f**k", "****ing". Typed so, by any swear's speaker.
        shape = re.compile(starred.replace("*", "[a-z]"))
        return next((word for word in _COVERED if shape.fullmatch(word)), None)
    around = [" ".join(_CONTEXT.findall(part.lower())) for part in (before, after)]
    # Only this sentence's words count.
    context = f"{re.split(r'[.!?]', around[0])[-1].strip()} _ {re.split(r'[.!?]', around[1])[0].strip()}".strip()
    for pattern, words in _GUESSES.get(len(starred), []):
        if re.search(pattern, context):
            return next((word for word in (words or "").split() if word in _hidden()), None)
    return None


def has_starred(text: str) -> bool:
    return _STARRED.search(text) is not None


def mark(text: str) -> str:
    """`text` with every starred-out word replaced by a guess, marked for `cover`."""
    if "*" not in text:
        return text
    letters = [c for c in _STARRED.sub("", text) if c.isalpha()]
    shouted = len(letters) > 1 and all(c.isupper() for c in letters)

    def filled(match: re.Match[str]) -> str:
        starred = match.group()
        inside = starred.strip("*")
        if starred.startswith("*") and starred.endswith("*") and inside.isalpha():
            return inside  # "**help**": stars around a word, for stress
        word = guess(starred, text[: match.start()], text[match.end():])
        said = word or _UNKNOWN
        return (MIDDLE if word else WHOLE) + (said.upper() if shouted else said)

    return _STARRED.sub(filled, text)


def shown(text: str) -> str:
    """Marked text as it may be shown: the bleeped part as stars."""
    def starred(match: re.Match[str]) -> str:
        word = match.group(2)
        if match.group(1) == WHOLE or word.lower() not in _COVERED:
            return "*" * len(word)
        start, end = _COVERED[word.lower()]
        return word[:start] + "*" * (end - start) + word[end:]
    return re.sub(rf"([{MARKS}])([A-Za-z]+)", starred, text)


def unmarked(text: str) -> str:
    return text.translate({ord(c): None for c in MARKS})


def without_marked(text: str) -> str:
    """`text` with the marked words left out, for when they cannot be covered."""
    return re.sub(r"\s+([,.!?])", r"\1", re.sub(rf"\s*[{MARKS}][A-Za-z]+(?:'[a-z]+)?", "", text)).strip(" ,")


# --- the sound ---------------------------------------------------------------

TONE_HZ = 1000.0
# A vowel in quick speech is over in a tenth of a second, too short to be heard
# as a bleep. The tone lasts at least this long and the rest waits for it.
TONE_SECONDS = 0.28
# How loud the tone is against the speech around it (a steady tone sounds louder
# than speech of the same strength).
TONE_LEVEL = 0.7
_FADE_SECONDS = 0.004
# The sounds left beside the tone are what tells one swear from another, and a
# final t is often hardly spoken: this long a piece on either side is made
# louder where it is fainter than this against the speech, up to four times.
_BESIDE_SECONDS = 0.09
_CLEAR_DB = -10.0
_MOST_GAIN = 4.0
# The cut is made this far on the speech's side of where the sound changes, so
# that nothing of the covered part is left over.
_MARGIN_SECONDS = 0.008
_LOUD_LETTERS = frozenset("aeiouylmnrw")  # voiced, with their strength in the low notes

# One letter with the seconds at which it was recognised; one word's letters.
Letter = tuple[str, float, float]


def _low_energy(samples: array, rate: int, step: int) -> list[float]:
    """Strength below some 500 Hz in decibels, every `step` samples: high in vowels, low in f, s, k and t."""
    share = 1 - math.exp(-2 * math.pi * 500 / rate)
    one = two = 0.0
    low = []
    for sample in samples:
        one += share * (sample - one)
        two += share * (one - two)
        low.append(two)
    return [10 * math.log10(math.sumprod(piece, piece) / step + 1.0) for piece in (
        low[i: i + step] for i in range(0, len(low) - step + 1, step))]


def _edge(samples: array, rate: int, left: Letter, right: Letter) -> float:
    """Where the sound of `left` gives way to that of `right`, in seconds."""
    middle = (left[2] + right[1]) / 2
    rises = (right[0] in _LOUD_LETTERS) - (left[0] in _LOUD_LETTERS)
    if not rises:
        return middle
    step = rate // 200  # 5 ms
    first = max(0, int((left[1] - 0.02) * rate))
    energy = _low_energy(samples[first: int((right[2] + 0.02) * rate)], rate, step)
    steepest, where = 0.0, middle
    for i in range(2, len(energy) - 1):
        change = rises * (energy[i] + energy[i + 1] - energy[i - 1] - energy[i - 2])
        if change > steepest:
            steepest, where = change, (first + i * step) / rate
    return where


def _tone(seconds: float, rate: int, strength: float) -> array:
    count, fade = int(seconds * rate), max(1, int(_FADE_SECONDS * rate))
    peak = min(32000.0, strength * math.sqrt(2))
    return array("h", [
        int(peak * min(1.0, i / fade, (count - 1 - i) / fade) * wave)
        for i, wave in zip(range(count), itertools.cycle(_period(rate)))])


@functools.cache
def _period(rate: int) -> list[float]:
    """The tone at full strength, for as long as it takes to repeat itself."""
    length = rate // math.gcd(rate, int(TONE_HZ))
    return [math.sin(2 * math.pi * TONE_HZ * i / rate) for i in range(length)]


def tone(rate: int = 32000, strength: float = 3000.0) -> bytes:
    """A bleep by itself, for a starred word that could not be found in the sound."""
    return _wav(_tone(TONE_SECONDS, rate, strength), rate)


def _wav(samples: array, rate: int) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())
    return out.getvalue()


def _hiss(samples: array, rate: int) -> float:
    """The strongest 10 ms of `samples` in the high notes, where f, s, k and t are."""
    step, best = rate // 100, 0
    changes = list(map(operator.sub, samples[1:], samples))
    for i in range(0, len(samples) - step, step // 2):
        piece = changes[i: i + step - 1]
        best = max(best, math.sumprod(piece, piece))
    return math.sqrt(best / step)


def _strength(samples: array, rate: int) -> float:
    """The root mean square of the louder half of `samples`, in 20 ms pieces: the speech without its pauses."""
    step = rate // 50
    values = samples.tolist()
    pieces = sorted(math.sumprod(piece, piece) / step for piece in (
        values[i: i + step] for i in range(0, len(values) - step + 1, step)))
    louder = pieces[len(pieces) // 2:]
    return math.sqrt(sum(louder) / len(louder)) if louder else 0.0


class _Plan:
    """Where the bleeps go in one take of a sentence, and how clear the sounds beside them are."""

    def __init__(self, wav: bytes, text: str, words: list[list[Letter]]):
        with wave.open(io.BytesIO(wav), "rb") as w:
            rate, samples = w.getframerate(), array("h", w.readframes(w.getnframes()))
        self.rate, self.samples = rate, samples
        spoken = re.findall(rf"[{MARKS}]?[a-z']+", text.lower())
        if len(spoken) != len(words):
            raise ValueError(f"{len(spoken)} words in the text, {len(words)} in the sound")
        ends = ("", 0.0, 0.0), ("", len(samples) / rate, len(samples) / rate)
        self.strength = _strength(samples, rate) * TONE_LEVEL
        beside = int(_BESIDE_SECONDS * rate)
        self.cuts: list[tuple[int, int]] = []
        self.kept: list[tuple[int, int, int, float]] = []  # (begin, end, the end away from the tone, level)
        done = 0
        for n, word in enumerate(spoken):
            if word[0] not in MARKS:
                continue
            letters = words[n]
            base = word[1:].split("'")[0]
            first, last = _COVERED.get(base, (0, len(base))) if word[0] == MIDDLE else (0, len(base))
            before = words[n - 1][-1] if n and words[n - 1] else ends[0]
            after = words[n + 1][0] if n + 1 < len(words) and words[n + 1] else ends[1]
            left = _edge(samples, rate, letters[first - 1], letters[first]) if first else (before[2] + letters[0][1]) / 2
            right = (_edge(samples, rate, letters[last - 1], letters[last]) if last < len(letters)
                     else (letters[-1][2] + after[1]) / 2)
            start = max(done, int((left - _MARGIN_SECONDS) * rate))
            stop = min(len(samples), max(start, int((right + _MARGIN_SECONDS) * rate)))
            # (is there a sound to keep here?, where it begins and ends, the end away from the tone)
            for kept, begin, end, far in ((first > 0, max(done, start - beside), start, -1),
                                          (last < len(letters), stop, min(len(samples), stop + beside), 1)):
                if kept:
                    level = 20 * math.log10((_hiss(samples[begin:end], rate) + 1) / (self.strength + 1))
                    self.kept.append((begin, end, far, level))
            self.cuts.append((start, stop))
            done = stop
        self.clarity = min((level for *_, level in self.kept), default=0.0)

    def sound(self) -> bytes:
        samples, rate, fade = self.samples, self.rate, max(1, int(_FADE_SECONDS * self.rate))
        for begin, end, far, level in self.kept:
            gain = min(_MOST_GAIN, 10 ** ((_CLEAR_DB - level) / 20))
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
            out.extend(_tone(max(TONE_SECONDS, (stop - start) / rate), rate, self.strength))
            for i in range(min(fade, len(samples) - stop)):  # ... nor where it goes on
                samples[stop + i] = int(samples[stop + i] * i / fade)
            done = stop
        out.extend(samples[done:])
        return _wav(out, rate)


def cover(takes: list[bytes], text: str, found: list[list[list[Letter]]]) -> bytes:
    """The clearest of `takes` (16-bit mono wavs of marked `text`), with its marked words bleeped.

    `found` says, for each take, where each letter of each word of the text
    is. The clearest is the one in which the fainter of the sounds left
    standing beside the bleeps is the strongest against the speech.
    """
    return max((_Plan(*take) for take in zip(takes, [text] * len(takes), found)), key=lambda plan: plan.clarity).sound()


if __name__ == "__main__":  # python -m deadlock_voice.bleep: what the chat stars here
    found, source = filter_patterns()
    print(f"{len(found)} patterns ({source})")
    print("Guessed behind stars:", ", ".join(sorted(_hidden(), key=list(_COVERED).index)) or "nothing")
    print("Never starred, so never guessed there:", ", ".join(word for word in _COVERED if word not in _hidden()))

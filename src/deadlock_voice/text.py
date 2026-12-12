"""Turning raw chat text into something worth speaking: shorthand, then spelling."""

from __future__ import annotations

import functools
import importlib.resources
import re
from dataclasses import dataclass, field

from symspellpy import SymSpell, Verbosity

from .dataset import unstretch

# Chat shorthand -> what should be said. Checked before the spell checker,
# which would otherwise "fix" these into unrelated words ("gg" -> "go").
SHORTHAND = {
    "gg": "good game", "ggs": "good games", "ggwp": "good game, well played",
    "wp": "well played", "gj": "good job", "nt": "nice try", "ns": "nice shot",
    "gl": "good luck", "hf": "have fun", "glhf": "good luck, have fun",
    "ty": "thank you", "thx": "thanks", "tyvm": "thank you very much",
    "np": "no problem", "nvm": "never mind", "mb": "my bad", "sry": "sorry",
    "pls": "please", "plz": "please", "idk": "I don't know", "ik": "I know",
    "omw": "on my way", "brb": "be right back", "rn": "right now",
    "mia": "missing", "inc": "incoming",
    "u": "you", "ur": "your", "r": "are", "k": "okay", "kk": "okay",
    "ez": "easy", "tho": "though", "bc": "because", "cuz": "because",
    "wtf": "what the hell", "omg": "oh my god",
    "dont": "don't", "cant": "can't", "wont": "won't", "didnt": "didn't",
    "doesnt": "doesn't", "isnt": "isn't", "wasnt": "wasn't", "im": "I'm",
    "ive": "I've", "youre": "you're", "thats": "that's", "whats": "what's",
}

_TOKEN = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*")

# Typed laughter: "haha", "hahaha", "ahahaha", "bwahaha", "mwahaha", "hehehe",
# "hohoho", "lol", "lolol", "lmao", "lmfao", "rofl", "kek", "xd". A lone "ha"
# or "heh" is a word, not a laugh.
_LAUGH = re.compile(
    r"(?:[abm]?[uw]?a?(?:h[aeo]h?){2,}h?|[bm][uw]+a(?:h[aeo]){1,}h?"
    r"|l+(?:o+l+)+z?|lu+lz?|lmf?ao+|rofl+|kek+w?|xd+|ja(?:ja)+|ha(?:ha)+s?)",
    re.IGNORECASE,
)
SPOKEN_LAUGH = "ha ha ha"


def is_laugh(word: str) -> bool:
    return _LAUGH.fullmatch(word) is not None


def split_laughs(text: str) -> list[tuple[str, bool]]:
    """Cut `text` into [(piece, is it laughter)], in order.

        "hahaha you fool lol"  ->  [("hahaha", True), ("you fool", False), ("lol", True)]

    Laughs next to each other (and the punctuation around them) merge into
    one piece. Pieces that hold no words are dropped.
    """
    pieces: list[tuple[str, bool]] = []
    end = 0

    def add(piece: str, laugh: bool) -> None:
        if laugh and pieces and pieces[-1][1]:
            return  # one laugh is enough
        if laugh or re.search(r"[A-Za-z0-9]", piece):
            pieces.append((piece.strip(" ,;:-"), laugh))

    for match in _TOKEN.finditer(text):
        if is_laugh(match.group()):
            add(text[end : match.start()], False)
            add(match.group(), True)
            end = match.end()
    add(text[end:], False)
    # Punctuation left behind by a removed laugh ("lol. nice" -> ". nice").
    return [(piece.lstrip(".!? "), laugh) if not laugh else (piece, laugh) for piece, laugh in pieces]


@functools.cache
def _english() -> SymSpell:
    """The English dictionary, loaded once for every hero."""
    spell = SymSpell(max_dictionary_edit_distance=2)
    spell.load_dictionary(str(importlib.resources.files("symspellpy") / "frequency_dictionary_en_82_765.txt"),
                          term_index=0, count_index=1)
    return spell


@dataclass
class Corrected:
    text: str
    changes: list[tuple[str, str]] = field(default_factory=list)  # (typed, spoken)


class ChatNormalizer:
    """Expands shorthand and spell-corrects, treating game vocabulary as correct.

    `game_words` are words the hero actually says in the game ("crumbum",
    "Infernus", "ult"). They are never changed, and near-misses are pulled
    toward them ("crumbun" -> "crumbum") in preference to ordinary English.
    """

    def __init__(self, game_words: set[str]):
        self._game_words = {w.lower() for w in game_words}
        self._english = _english()
        # Words only the game uses ("crumbum", "Infernus") become correction
        # targets. Short ones are left out: subtitle debris like "th" (from
        # "4th") would otherwise sit one edit away from half the language.
        # Nor anything with an apostrophe: the dictionary has no contractions,
        # which does not make "ain't" or "you're" game vocabulary.
        self.game_only = {
            w for w in self._game_words - self._english.words.keys() if len(w) >= 4 and "'" not in w
        }
        # In a dictionary of their own, beside the English one that every
        # hero shares: loading English takes over a second.
        self._game = SymSpell(max_dictionary_edit_distance=2)
        for word in self.game_only:
            self._game.create_dictionary_entry(word, 1)

    def __call__(self, text: str) -> Corrected:
        changes: list[tuple[str, str]] = []

        def fix(match: re.Match[str]) -> str:
            typed = match.group()
            spoken = self._fix_word(typed)
            if spoken.lower() != typed.lower():
                changes.append((typed, spoken))
            return spoken

        return Corrected(_TOKEN.sub(fix, text.strip()), changes)

    def _fix_word(self, word: str) -> str:
        lower = word.lower()
        if lower in self._game_words:
            return word
        if lower in SHORTHAND:
            return SHORTHAND[lower]
        if is_laugh(lower):
            return SPOKEN_LAUGH
        if unstretch(lower) != lower:  # "noooo": speakable() cuts it back to "no"
            return word
        if lower in self._english.words or "'" in word or len(word) < 3:
            return word
        # Short words have many neighbours one edit away; only trust a single
        # edit there. Longer words can absorb two.
        budget = 1 if len(word) <= 4 else 2
        hits = [hit for spell in (self._english, self._game)
                for hit in spell.lookup(lower, Verbosity.CLOSEST, max_edit_distance=budget)]
        if not hits:
            return word  # unknown and nothing close: leave it for the TTS front end
        closest = min(hit.distance for hit in hits)
        hits = [hit for hit in hits if hit.distance == closest]
        fixed = min(hits, key=lambda hit: self._rank(lower, hit.term, hit.count)).term
        return fixed.capitalize() if word[0].isupper() else fixed

    def _rank(self, typed: str, candidate: str, count: int) -> tuple:
        """Sort key among candidates at the same edit distance; lowest wins.

        Raw word frequency alone picks "red" for "redy" and "below" for
        "yelow". Typos mostly swap neighbouring letters or drop one, so those
        shapes are preferred before frequency gets a say.
        """
        swapped = len(candidate) == len(typed) and sorted(candidate) == sorted(typed)
        letters = iter(candidate)
        dropped_letter = all(c in letters for c in typed)  # typed is a subsequence
        return (
            candidate not in self.game_only,
            not swapped,
            not dropped_letter,
            candidate[0] != typed[0],
            -count,
        )

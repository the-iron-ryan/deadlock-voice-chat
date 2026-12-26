"""Turns raw chat text into something worth speaking.

In this order: clutter is removed (emoticons), words the game has starred out
(*****) are guessed and marked to be bleeped (bleep.py), shorthand is said in
full and typos in long words are fixed, digits become number words, and commas
go in where a speaker would pause.

Every rule here was checked against messages typed in real matches. Those are
short (two words is typical), unpunctuated, and full of slang and names, so an
unknown short word is left as typed: it is far more often slang than a typo.
The word lists the rules consult are in `config/chat.yaml`.
"""

from __future__ import annotations

import functools
import importlib.resources
import re
from dataclasses import dataclass, field
from typing import Any

from symspellpy import SymSpell, Verbosity

from . import config
from .bleep import MARKS, has_starred, mark
from .dataset import word_frequency, unstretch
from .heroes import HEROES

Change = tuple[str, str]
"""One rewrite that was made: the word as typed, and what is said for it."""

Phrase = tuple[str, ...]
"""A set phrase, as its words in lower case."""

SETTINGS: dict[str, Any] = config.load("chat")


def word_set(section: dict[str, str], key: str) -> frozenset[str]:
    """Read one block of space-separated words from the settings as a set."""
    return frozenset(config.words(section[key]))


SHORTHAND: dict[str, str] = SETTINGS["shorthand"]
ALWAYS_SHORTHAND: frozenset[str] = word_set(SETTINGS, "always_shorthand")
GLUED_UNITS: dict[str, str] = SETTINGS["glued_units"]
SLANG: frozenset[str] = word_set(SETTINGS, "slang")

VERY_COMMON_COUNT: int = SETTINGS["spelling"]["very_common_count"]
LONG_WORD_LETTERS: int = SETTINGS["spelling"]["long_word_letters"]
NAME_TOO_COMMON_COUNT: int = SETTINGS["spelling"]["name_too_common_count"]

LETTER_WORD: re.Pattern[str] = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*")

# Typed laughter: "haha", "hahaha", "ahahaha", "bwahaha", "mwahaha", "hehehe",
# "hohoho", "lol", "lolol", "lmao", "lmfao", "rofl", "kek", "xd". A lone "ha"
# or "heh" is a word, not a laugh.
LAUGH: re.Pattern[str] = re.compile(
    r"(?:[abm]?[uw]?a?(?:h[aeo]h?){2,}h?|[bm][uw]+a(?:h[aeo]){1,}h?"
    r"|l+(?:o+l+)+z?|lu+lz?|lmf?[ao]{2,}|rofl+|kek+w?|xd+|ja(?:ja)+|ha(?:ha)+s?)",
    re.IGNORECASE,
)
# The comma rules know this phrase too (closed_phrases and set_off_phrases in chat.yaml).
SPOKEN_LAUGH: str = "ha ha ha"


def is_laugh(word: str) -> bool:
    """Tell whether a word is typed laughter, such as "hahaha" or "lol"."""
    return LAUGH.fullmatch(word) is not None


def split_laughs(text: str) -> list[tuple[str, bool]]:
    """Cut a message into its laughs and the speech between them.

    Laughs next to each other (and the punctuation around them) merge into
    one piece, and pieces that hold no words are dropped.

    Returns
    -------
    list[tuple[str, bool]]
        Each piece in order, with whether it is laughter: "hahaha you fool
        lol" gives ``[("hahaha", True), ("you fool", False), ("lol", True)]``.
    """
    pieces: list[tuple[str, bool]] = []
    end = 0

    def add(piece: str, laugh: bool) -> None:
        if laugh and pieces and pieces[-1][1]:
            return
        if laugh or re.search(r"[A-Za-z0-9]", piece):
            pieces.append((piece.strip(" ,;:-"), laugh))

    for match in LETTER_WORD.finditer(text):
        if is_laugh(match.group()):
            add(text[end : match.start()], False)
            add(match.group(), True)
            end = match.end()
    add(text[end:], False)
    # Punctuation left behind by a removed laugh ("lol. nice" -> ". nice").
    return [(piece.lstrip(".!? "), laugh) if not laugh else (piece, laugh) for piece, laugh in pieces]


SMALL_NUMBERS: list[str] = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
TENS: list[str] = "twenty thirty forty fifty sixty seventy eighty ninety".split()
IRREGULAR_ORDINALS: dict[str, str] = {
    "one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
    "nine": "ninth", "twelve": "twelfth",
}
NUMBER_WORDS: frozenset[str] = frozenset(
    [*SMALL_NUMBERS, *TENS, "hundred", "thousand", "million", "billion", "point"]
)
# Where `number_words` runs out of words: at two thousand billion.
NUMBER_WORDS_END: int = 2 * 10**12


def below_thousand(n: int) -> list[str]:
    """Give the words of a number from 0 to 999."""
    words: list[str] = []
    if n >= 100:
        words += [SMALL_NUMBERS[n // 100], "hundred"]
        n %= 100
    if n >= 20:
        words.append(TENS[n // 10 - 2])
        n %= 10
    if n or not words:
        words.append(SMALL_NUMBERS[n])
    return words


def number_words(n: int) -> str:
    """Give a number as it is said: 4 "four", 679 "six hundred seventy nine", 1500 "fifteen hundred"."""
    if n < 1000:
        return " ".join(below_thousand(n))
    if n < 10_000 and n % 100 == 0 and n % 1000:
        return " ".join(below_thousand(n // 100)) + " hundred"
    words: list[str] = []
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand")):
        if n >= size:
            words += [*below_thousand(n // size % 1000 if size < 10**9 else n // size), name]
            n %= size
    return " ".join(words + (below_thousand(n) if n else []))


def ordinal_words(n: int) -> str:
    """Give a number as a place in an order: 2 "second", 21 "twenty first"."""
    *first, last = number_words(n).split()
    last = IRREGULAR_ORDINALS.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return " ".join([*first, last])


def digit_by_digit(digits: str) -> str:
    """Give each digit as a word of its own: "007" is "zero zero seven"."""
    return " ".join(SMALL_NUMBERS[int(d)] for d in digits)


def whole_number_words(digits: str) -> str:
    """Give a run of typed digits as words: as one number, or digit by digit after a leading zero."""
    if len(digits) > 9:
        # Nobody types a number this long to have it read: it is a key held down.
        digits = re.sub(r"(\d)\1{2,}", r"\1\1\1", digits)[:9]
        return number_words(int(digits)) if len(digits) <= 4 and digits[0] != "0" else digit_by_digit(digits)
    if len(digits) > 1 and digits[0] == "0":
        return digit_by_digit(digits)
    return number_words(int(digits))


def ordinal_of_digits(digits: str) -> str:
    """Give the digits of a typed ordinal ("2nd", "100th") as words."""
    if int(digits) >= NUMBER_WORDS_END:
        return whole_number_words(digits)  # a key held down: the number alone, the ending dropped
    return ordinal_words(int(digits))


def spell_numbers(text: str, changes: list[Change] | None = None) -> str:
    """Write the digits in a message as the words a player would say: "4 mid" becomes "four mid".

        "679" six hundred seventy nine      "1,2,3", "1 2 3" one, two, three    "2nd" second
        "3k"  three k                       "1v3" one v three          "50%" fifty percent
        "5:30", "0/7/2"  five thirty, zero seven two                   "3.5" three point five

    Left to the speech engine, a number is read correctly but counts for
    nothing where voice.py judges a take by the length of its sentence: its
    takes were thrown out as too long, and what was kept was cut off or
    rushed. Letters glued to a number are set apart and said as letters.

    Parameters
    ----------
    changes : list[Change], optional
        A list to which each number rewritten is added, as (typed, spoken).
    """
    def said(typed: str, spoken: str) -> str:
        if changes is not None:
            changes.append((typed, spoken))
        return spoken

    text = re.sub(r"(?<![\d,])\d{1,3}(?:,\d{3})+(?![\d,])", lambda m: m.group().replace(",", ""), text)
    text = re.sub(r"(?<=\d),(?=\d)", ", ", text)
    # "1 2 3" is a count, said with a beat between. A score ("0/7/2") is not.
    text = re.sub(r"(?<![\w.,])\d+(?: \d+){2,}(?![\w.,])", lambda m: m.group().replace(" ", ", "), text)
    text = re.sub(r"(?<=\d)[:/\-](?=\d)", " ", text)
    text = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", lambda m: said(m.group(), ordinal_of_digits(m.group(1))),
                  text, flags=re.IGNORECASE)
    text = re.sub(r"(?<=\d)(?=[A-Za-z])|(?<=[A-Za-z])(?=\d)", " ", text)
    text = re.sub(r"(?<=\d)\s?%", " percent", text)
    text = re.sub(r"#(?=\d)", "number ", text)
    text = re.sub(r"(?<![\w.])\+(?=\d)", "plus ", text)
    text = re.sub(
        r"(?<![\d.])(\d+)\.(\d+)(?![\d.])",
        lambda m: said(m.group(), f"{whole_number_words(m.group(1))} point {digit_by_digit(m.group(2))}"),
        text,
    )
    return re.sub(r"\d+", lambda m: said(m.group(), whole_number_words(m.group())), text)


# The word lists of the comma rules; chat.yaml says what each one is for.
COMMAS: dict[str, Any] = SETTINGS["commas"]

COMMA_WORD: re.Pattern[str] = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z]+)*")

# Longest first, so that "thank you very much" is found before "thank you".
CLOSED_PHRASES: list[Phrase] = sorted(
    (tuple(phrase.split()) for phrase in COMMAS["closed_phrases"]), key=len, reverse=True
)
SET_OFF_PHRASES: frozenset[Phrase] = frozenset(tuple(phrase.split()) for phrase in COMMAS["set_off_phrases"])
# Set off like the others, but a pause follows it only before a name or a tag ("what the hell, lash").
WHAT_THE_HELL: Phrase = ("what", "the", "hell")
CARRIES_ON: frozenset[str] = word_set(COMMAS, "carries_on")
NOT_BEFORE_PHRASE: frozenset[str] = word_set(COMMAS, "not_before_phrase")
OPENERS: frozenset[str] = word_set(COMMAS, "openers")
SECOND_OPENER: frozenset[str] = word_set(COMMAS, "second_opener")
ADDRESSED: frozenset[str] = word_set(COMMAS, "addressed")
SUBJECT_NEXT: frozenset[str] = word_set(COMMAS, "subject_next")
TAGS: frozenset[str] = word_set(COMMAS, "tags")
NOUN_PHRASE: frozenset[str] = word_set(COMMAS, "noun_phrase")
CLAUSE_STARTS: frozenset[str] = word_set(COMMAS, "clause_starts")
NOT_BEFORE_THEN: frozenset[str] = word_set(COMMAS, "not_before_then")
PLACES: frozenset[str] = word_set(COMMAS, "places")
AFTER_NAME: frozenset[str] = word_set(COMMAS, "after_name")
BEFORE_NAME: frozenset[str] = word_set(COMMAS, "before_name")


@functools.cache
def hero_names() -> frozenset[str]:
    """Collect the single words a hero is called by ("haze", "geist"), for telling who a message speaks to."""
    names: set[str] = set()
    for info in HEROES.values():
        words = re.findall(r"[a-z]+", info.get("game_name", info["name"]).split("(")[0].lower())
        if words and len(words[-1]) >= (3 if len(words) == 1 else 4) and words[-1] not in NUMBER_WORDS and (
                len(words) == 1 or word_frequency().get(words[-1], 0) < NAME_TOO_COMMON_COUNT):
            names.add(words[-1])
    return frozenset(names)


def sentence_with_commas(sentence: str, names: frozenset[str]) -> str:
    """Put the commas of `add_commas` into one sentence."""
    found = list(COMMA_WORD.finditer(sentence))
    words = [m.group().lower() for m in found]
    n = len(words)
    if n < 2:
        return sentence
    comma_after: set[int] = set()  # indices into `words`

    # Set phrases, longest first, each word in at most one.
    phrases: list[tuple[int, int, Phrase]] = []
    taken: set[int] = set()
    for phrase in [*CLOSED_PHRASES, WHAT_THE_HELL]:
        for a in range(n - len(phrase) + 1):
            span = range(a, a + len(phrase))
            if tuple(words[a : a + len(phrase)]) == phrase and not taken & set(span):
                phrases.append((a, a + len(phrase), phrase))
                taken |= set(span)
    for a, b, phrase in phrases:
        if b < n and (words[b] in names or words[b] in TAGS if phrase == WHAT_THE_HELL
                      else words[b] not in CARRIES_ON):
            comma_after.add(b - 1)
        if a > 0 and phrase in SET_OFF_PHRASES and words[a - 1] not in NOT_BEFORE_PHRASE:
            comma_after.add(a - 1)

    # "hello, its me"; "oh no, he's back"; "hey guys, group up"; not "bro is cooked".
    if (words[0] in OPENERS or is_laugh(words[0])) and 0 not in taken and n >= 3 and words[1] not in SUBJECT_NEXT:
        if (words[1] in SECOND_OPENER or words[1] in ADDRESSED or words[1] in names) and n >= 4:
            comma_after.add(1)
        elif words[1] not in SECOND_OPENER:
            comma_after.add(0)
    # "lash, stop feeding"
    if words[0] in names and words[1] in AFTER_NAME:
        comma_after.add(0)

    last = n - 1
    # "you're not carrying anything, man"; not "it's me, the big rat man".
    if words[last] in TAGS and last >= 2 and not {words[last - 1], words[last - 2]} & NOUN_PHRASE:
        comma_after.add(last - 1)
    # "you can't do that, lash"
    if words[last] in names and last >= 2 and words[last - 1] in BEFORE_NAME:
        comma_after.add(last - 1)

    for k in range(1, last):
        word, following = words[k], words[k + 1]
        if word in ("but", "which") and k >= 2:
            comma_after.add(k - 1)
        elif word == "because" and k >= 3:
            comma_after.add(k - 1)
        elif word in ("and", "so") and k >= 3 and following in CLAUSE_STARTS:
            comma_after.add(k - 1)
        elif word == "then" and k >= 2 and words[k - 1] not in NOT_BEFORE_THEN:
            comma_after.add(k - 1)
    # "two top, one mid": call-outs one after another.
    counted = False
    for k in range(n):
        if words[k] in NUMBER_WORDS and (k == 0 or words[k - 1] not in NUMBER_WORDS):
            if counted and words[k - 1] in PLACES:
                comma_after.add(k - 1)
            counted = True

    out: list[str] = []
    end = 0
    for k in sorted(comma_after):
        if k >= last or not sentence[found[k].end() : found[k + 1].start()].isspace():
            continue  # the end of the sentence, or punctuated already
        out.append(sentence[end : found[k].end()] + ",")
        end = found[k].end()
    return "".join(out) + sentence[end:]


def add_commas(text: str, names: frozenset[str] | None = None) -> str:
    """Put a comma where a speaker would pause and the typist put nothing.

        "hello its me"                      ->  "hello, its me"
        "gg wp"  (as "good game well played")  ->  "good game, well played"
        "you're not dead because ..."       ->  "you're not dead, because ..."
        "two top one mid"                   ->  "two top, one mid"

    Each sentence is taken by itself, and punctuation that is already there is kept.

    Parameters
    ----------
    names : frozenset[str], optional
        The words that name a hero, in lower case; `hero_names()` when left out.
    """
    names = hero_names() if names is None else names
    return "".join(sentence_with_commas(part, names) for part in re.findall(r"[^.!?]+[.!?]*|[.!?]+", text))


# What looks like a face with x or 8 for eyes but is not one: a number or score ("83", "8/3", "8-3"), a word in one
# case ("xp", "XP", "Xo"), and "xD", which is a laugh. "xP", "8D" and "x-D" stay faces.
NOT_A_FACE: str = r"(?!(?:8[/\-]*3[3/]*|[xX]D+|[xX][po]+|X[DPO]+)(?!\S))"
EMOTICON: re.Pattern[str] = re.compile(
    r"(?<!\S)" + NOT_A_FACE + r"(?:[:;=xX8][\-^']?[)(\]\[DPpOo3/\\|*]+|<3+|\^\^|[oO0T;>]_+[oO0T;<])(?!\S)"
)
# A word that mixes letters and digits, such as "m8" or "n1".
WORD_WITH_DIGITS: re.Pattern[str] = re.compile(
    r"(?<![A-Za-z0-9])(?=[a-z0-9]*[a-z])(?=[a-z0-9]*\d)[a-z0-9]+(?![A-Za-z0-9])", re.IGNORECASE
)


def has_words(text: str) -> bool:
    """Tell whether a message holds anything to say, which "?", ":)" and "<3" do not."""
    text = EMOTICON.sub(" ", text)
    return has_starred(text) or re.search(r"[A-Za-z0-9]", text) is not None


@functools.cache
def english_dictionary() -> SymSpell:
    """Load the English spelling dictionary, once for every hero, since it takes over a second."""
    spell = SymSpell(max_dictionary_edit_distance=2)
    spell.load_dictionary(str(importlib.resources.files("symspellpy") / "frequency_dictionary_en_82_765.txt"),
                          term_index=0, count_index=1)
    return spell


def cased_like(typed: str, word: str) -> str:
    """Give `word` a capital when `typed` began with one."""
    return word.capitalize() if typed[0].isupper() else word


@dataclass
class Corrected:
    """A chat message made ready to speak, with the rewrites that got it there."""

    text: str
    changes: list[Change] = field(default_factory=list)


class ChatNormalizer:
    """Turns chat as typed into the words to say, for one hero.

    Parameters
    ----------
    game_words : set[str]
        Words the hero actually says in the game ("crumbum", "Infernus",
        "ult"). They are never changed, and a typo in a long word is pulled
        toward them ("crumbun" to "crumbum") in preference to ordinary English.

    Attributes
    ----------
    game_only : set[str]
        The game words that English does not have, which are the ones a typo
        may be corrected into. Short ones are left out, because subtitle
        debris like "th" (from "4th") would sit one edit away from half the
        language; so is anything with an apostrophe, because the dictionary
        has no contractions, which does not make "ain't" game vocabulary.
    """

    def __init__(self, game_words: set[str]) -> None:
        self.game_words: set[str] = {w.lower() for w in game_words}
        self.english: SymSpell = english_dictionary()
        self.game_only: set[str] = {
            w for w in self.game_words - self.english.words.keys() if len(w) >= 4 and "'" not in w
        }
        # A dictionary of the hero's own, beside the English one that every hero shares.
        self.game_dictionary: SymSpell = SymSpell(max_dictionary_edit_distance=2)
        for word in self.game_only:
            self.game_dictionary.create_dictionary_entry(word, 1)

    def __call__(self, text: str) -> Corrected:
        """Make one chat message ready to speak."""
        changes: list[Change] = []

        def said(typed: str, spoken: str) -> str:
            if spoken.lower() != typed.lower():
                changes.append((typed, spoken))
            return spoken

        text = mark(EMOTICON.sub(" ", text))
        text = re.sub(r"\s+", " ", re.sub(r"\*{2,}", " ", text)).strip()
        text = re.sub(r"\s+([,.!?])", r"\1", text)  # "got me :)" leaves no space before the full stop
        # "m8", "n1": before anything takes the digits for a number.
        text = WORD_WITH_DIGITS.sub(lambda m: said(m.group(), SHORTHAND.get(m.group().lower(), m.group())), text)

        def fix(match: re.Match[str]) -> str:
            typed = match.group()
            before, after = text[: match.start()][-1:], text[match.end() :][:1]
            if before and before in MARKS:
                return typed  # to be bleeped: already the word it should be
            if before.isdigit() or after.isdigit():
                # "3k", "1v3", "x2", "2nd": part of how the number is written.
                return said(typed, GLUED_UNITS.get(typed.lower(), typed))
            if not typed.isupper() and not typed[1:].islower() and len(typed) > 1:
                typed = typed[0] + typed[1:].lower()  # "ooF", "SHut": a slip of the shift key
            return said(match.group(), self.fix_word(typed))

        text = LETTER_WORD.sub(fix, text)
        text = spell_numbers(text, changes)
        return Corrected(add_commas(text), changes)

    def fix_word(self, word: str) -> str:
        """Give the word to say for one typed word: shorthand in full, a typo put right, or the word itself."""
        lower = word.lower()
        if lower in SHORTHAND and (lower not in self.game_words or lower in ALWAYS_SHORTHAND):
            return SHORTHAND[lower]
        if lower in self.game_words:
            return word
        if is_laugh(lower):
            return SPOKEN_LAUGH
        if unstretch(lower) != lower:  # "noooo": dataset.speakable cuts it back to "no"
            return word
        if lower in self.english.words or "'" in word or len(word) < 3 or lower in SLANG:
            return word
        if lower.endswith("in") and lower + "g" in self.english.words:
            return word + "g"  # "cookin": the speech engine guesses at these
        if self.is_inflected_game_word(lower):
            return word  # "ulting", "parrying"
        if len(word) < LONG_WORD_LETTERS:
            # Slang or a name far more often than a typo: only two letters the
            # wrong way round in a very common word are put right ("teh").
            hits = [hit for hit in self.english.lookup(lower, Verbosity.CLOSEST, max_edit_distance=1)
                    if sorted(hit.term) == sorted(lower) and hit.count >= VERY_COMMON_COUNT]
            if not hits:
                return word
            return cased_like(word, max(hits, key=lambda hit: hit.count).term)
        hits = [hit for spell in (self.english, self.game_dictionary)
                for hit in spell.lookup(lower, Verbosity.CLOSEST, max_edit_distance=2)]
        if not hits:
            return word  # unknown and nothing close: leave it for the speech engine
        closest = min(hit.distance for hit in hits)
        hits = [hit for hit in hits if hit.distance == closest]
        return cased_like(word, min(hits, key=lambda hit: self.rank(lower, hit.term, hit.count)).term)

    def is_inflected_game_word(self, lower: str) -> bool:
        """Tell whether this is a game word with an ending the game never says it with ("ult", "ulting")."""
        for ending in ("ing", "ed", "es", "ers", "er", "s", "d", "in"):
            stem = lower[: -len(ending)]
            if lower.endswith(ending) and len(stem) >= 3 and (
                    stem in self.game_words or stem + "e" in self.game_words
                    or (len(stem) >= 4 and stem[-1] == stem[-2] and stem[:-1] in self.game_words)):
                return True
        return False

    def rank(self, typed: str, candidate: str, count: int) -> tuple[bool, bool, bool, bool, int]:
        """Give the sort key among candidates at the same edit distance, of which the lowest wins.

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

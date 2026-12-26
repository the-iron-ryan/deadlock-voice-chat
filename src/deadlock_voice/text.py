"""Turning raw chat text into something worth speaking.

In this order: clutter is removed (emoticons), words the game has starred out
(*****) are guessed and marked to be bleeped (bleep.py),
shorthand is said in full and typos in long words are fixed, digits become
number words, and commas go in where a speaker would pause.

Every rule here was checked against messages typed in real matches. Those are
short (two words is typical), unpunctuated, and full of slang and names, so an
unknown short word is left as typed: it is far more often slang than a typo.
"""

from __future__ import annotations

import functools
import importlib.resources
import re
from dataclasses import dataclass, field

from symspellpy import SymSpell, Verbosity

from .bleep import MARKS, has_starred, mark
from .dataset import _word_frequency, unstretch
from .heroes import HEROES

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
    # More contractions typed without the apostrophe. Left out: the ones that
    # are also words ("were", "well", "its", "lets", "id").
    "theres": "there's", "hes": "he's", "shes": "she's", "whos": "who's", "wheres": "where's",
    "hows": "how's", "yall": "y'all", "ill": "I'll", "youll": "you'll", "youve": "you've",
    "theyre": "they're", "theyll": "they'll", "theyve": "they've", "weve": "we've", "itll": "it'll",
    "arent": "aren't", "werent": "weren't", "couldnt": "couldn't", "shouldnt": "shouldn't",
    "wouldnt": "wouldn't", "havent": "haven't", "hasnt": "hasn't", "hadnt": "hadn't", "aint": "ain't",
    "cmon": "come on",
    # Seen in real matches, or their near relations.
    "ok": "okay", "nw": "no worries", "ye": "yeah", "j": "just", "ggez": "good game, easy", "gw": "good work",
    "n1": "nice one", "srry": "sorry", "thnx": "thanks", "tnx": "thanks", "tysm": "thank you so much",
    "yw": "you're welcome", "ofc": "of course", "obv": "obviously", "ppl": "people", "smth": "something",
    "prob": "probably", "probs": "probably", "abt": "about", "tbh": "to be honest", "ngl": "not gonna lie",
    "imo": "in my opinion", "fr": "for real", "btw": "by the way", "lmk": "let me know",
    "wdym": "what do you mean", "idc": "I don't care", "ikr": "I know, right", "smh": "shaking my head",
    "wth": "what the hell", "stfu": "shut up", "gtfo": "get out", "ffs": "for god's sake",
    "omfg": "oh my god", "gtg": "got to go", "g2g": "got to go", "cya": "see you", "gn": "good night",
    "dmg": "damage", "lvl": "level", "jg": "jungle", "dc": "disconnect", "dced": "disconnected",
    "dcd": "disconnected", "dcing": "disconnecting", "vs": "versus",
    # Digits standing in for sounds.
    "m8": "mate", "gr8": "great", "b4": "before", "l8r": "later", "l8": "late", "w8": "wait",
    "h8": "hate", "any1": "anyone", "some1": "someone", "no1": "no one", "every1": "everyone",
    "u2": "you too", "2day": "today", "2nite": "tonight", "4u": "for you",
}

# Chat and game words the dictionary does not know. They are said as typed,
# never "corrected" into a neighbour (pronunciations.rep has the ones the TTS
# front end would otherwise spell out letter by letter).
SLANG = frozenset("""
    poggers pogchamp copium griefing smurfing tryhard tryharding deadass highkey ganking skibidi
    cooldown cooldowns lifesteal respawn respawning respawned debuff debuffs debuffed stunlock
    stunlocked outplayed misplay misplayed gameplay teamfight teamfights laning jungling backdoor
    backdoored backdooring matchmaking splitpush splitpushing unlucky
""".split())

_TOKEN = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*")

# Typed laughter: "haha", "hahaha", "ahahaha", "bwahaha", "mwahaha", "hehehe",
# "hohoho", "lol", "lolol", "lmao", "lmfao", "rofl", "kek", "xd". A lone "ha"
# or "heh" is a word, not a laugh.
_LAUGH = re.compile(
    r"(?:[abm]?[uw]?a?(?:h[aeo]h?){2,}h?|[bm][uw]+a(?:h[aeo]){1,}h?"
    r"|l+(?:o+l+)+z?|lu+lz?|lmf?[ao]{2,}|rofl+|kek+w?|xd+|ja(?:ja)+|ha(?:ha)+s?)",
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


_SMALL = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
          "fifteen sixteen seventeen eighteen nineteen").split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_ORDINALS = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
             "nine": "ninth", "twelve": "twelfth"}
NUMBER_WORDS = frozenset([*_SMALL, *_TENS, "hundred", "thousand", "million", "billion", "point"])


def _below_thousand(n: int) -> list[str]:
    words = []
    if n >= 100:
        words += [_SMALL[n // 100], "hundred"]
        n %= 100
    if n >= 20:
        words.append(_TENS[n // 10 - 2])
        n %= 10
    if n or not words:
        words.append(_SMALL[n])
    return words


def number_words(n: int) -> str:
    """`n` as it is said: 4 "four", 679 "six hundred seventy nine", 1500 "fifteen hundred"."""
    if n < 1000:
        return " ".join(_below_thousand(n))
    if n < 10_000 and n % 100 == 0 and n % 1000:
        return " ".join(_below_thousand(n // 100)) + " hundred"
    words = []
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand")):
        if n >= size:
            words += [*_below_thousand(n // size % 1000 if size < 10**9 else n // size), name]
            n %= size
    return " ".join(words + (_below_thousand(n) if n else []))


def ordinal_words(n: int) -> str:
    *first, last = number_words(n).split()
    last = _ORDINALS.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return " ".join([*first, last])


def _digit_words(digits: str) -> str:
    return " ".join(_SMALL[int(d)] for d in digits)


def _whole_number(digits: str) -> str:
    if len(digits) > 9:
        # Nobody types a number this long to have it read: it is a key held down.
        digits = re.sub(r"(\d)\1{2,}", r"\1\1\1", digits)[:9]
        return number_words(int(digits)) if len(digits) <= 4 and digits[0] != "0" else _digit_words(digits)
    if len(digits) > 1 and digits[0] == "0":
        return _digit_words(digits)
    return number_words(int(digits))


def spell_numbers(text: str, changes: list[tuple[str, str]] | None = None) -> str:
    """Digits as the words a player would say: "4 mid" -> "four mid".

        "679" six hundred seventy nine      "1,2,3", "1 2 3" one, two, three    "2nd" second
        "3k"  three k                       "1v3" one v three          "50%" fifty percent
        "5:30", "0/7/2"  five thirty, zero seven two                   "3.5" three point five

    Left to the TTS front end, a number is read correctly but counts for
    nothing where a sentence's length is judged (`HeroVoice._plausible`): its
    takes were thrown out as too long, and what was kept was cut off or
    rushed. Letters glued to a number are set apart and said as letters.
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
    text = re.sub(r"\b(\d{1,9})(?:st|nd|rd|th)\b", lambda m: said(m.group(), ordinal_words(int(m.group(1)))),
                  text, flags=re.IGNORECASE)
    text = re.sub(r"(?<=\d)(?=[A-Za-z])|(?<=[A-Za-z])(?=\d)", " ", text)
    text = re.sub(r"(?<=\d)\s?%", " percent", text)
    text = re.sub(r"#(?=\d)", "number ", text)
    text = re.sub(r"(?<![\w.])\+(?=\d)", "plus ", text)
    text = re.sub(r"(?<![\d.])(\d+)\.(\d+)(?![\d.])",
                  lambda m: said(m.group(), f"{_whole_number(m.group(1))} point {_digit_words(m.group(2))}"), text)
    return re.sub(r"\d+", lambda m: said(m.group(), _whole_number(m.group())), text)


# --- Commas -------------------------------------------------------------
#
# Chat is typed without punctuation; said without a pause it runs together.
# A comma goes in only where a speaker would nearly always pause, since a
# wrong one costs a hesitation in the middle of a phrase. The word lists are
# closed on purpose: a rule that needs to know whether a word is a verb or a
# noun is not here.

_WORD = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z]+)*")

# Said as a unit, complete in itself: a pause after it, unless what follows
# carries it on ("good job ON urn", "thanks FOR the heal").
_CLOSED = sorted((tuple(phrase.split()) for phrase in (
    "good game", "good games", "well played", "good job", "good work", "nice try", "nice shot", "nice one",
    "good luck", "have fun", "thank you", "thank you very much", "thank you so much", "thanks", "no problem",
    "never mind", "my bad", "sorry", "be right back", "no worries", "oh my god", "ha ha ha", "see you",
    "good night", "you're welcome", "for real", "to be honest", "not gonna lie", "by the way", "of course",
    "got to go",
)), key=len, reverse=True)
# The ones that also get a pause in front ("yea, what the hell"). Not those
# that follow a verb as easily as they stand alone ("I'm sorry", "we have fun").
_SET_OFF = {tuple(phrase.split()) for phrase in (
    "good game", "good games", "well played", "good job", "good work", "nice try", "nice shot", "good luck",
    "thank you", "no problem", "never mind", "my bad", "no worries", "oh my god", "what the hell", "ha ha ha",
    "be right back", "by the way", "to be honest", "not gonna lie", "of course", "got to go",
)}
_CARRIES_ON = frozenset("""for to on in at with of that if when about from than as a an the so very too and or
    but is was are were it this by then""".split())
_NOT_BEFORE_PHRASE = frozenset("""and or but a an the very really so such was is are were be been not that this
    its it's what for of to with say said saying says means mean no i'm am""".split())

_OPENERS = frozenset("""hello hi hey yo ok okay yeah yea yes yep yup ya nah nope oh wow damn dang bruh bro man
    dude oops ugh hmm welp omg jesus lol""".split())
_SECOND_OPENER = frozenset("no yeah yea yes well man boy god my damn wow right okay ok lord dear".split())
_ADDRESSED = frozenset("guys all everyone everybody team boys bro man dude chat lads folks".split())
# "bro is cooked": the opener is the subject, not a greeting.
_SUBJECT_NEXT = frozenset("""is was has had got just really thinks think can't cant didn't didnt doesn't doesnt
    be keeps went said needs wants will would should could isn't isnt ain't aint thought tried missed died left
    did does never still actually literally of up down who that the in on""".split())

_TAGS = frozenset("man bro bruh dude guys mate fam though tho please boy buddy pal".split())
_NOUN_PHRASE = frozenset("""a an the da my your our his her their this that these those old big little good bad
    poor dead mad same new young fat dear no every some any one""".split())

_PRONOUNS = frozenset("""i we he she they you it i'm we're he's she's they're you're it's i'll we'll then now
    just still""".split())
_NOT_BEFORE_THEN = frozenset("and but since back until by till or if".split())
_PLACES = frozenset("""mid top bot bottom yellow green blue purple orange left right here there missing base
    jungle urn lane side middle""".split())
_AFTER_NAME = frozenset("""stop go come push help back wait use buy get group ult heal look focus kill take
    defend split farm stay leave follow save watch careful please thanks nice good great why what where how
    can could are you your you're""".split())
_BEFORE_NAME = frozenset("""that it this me us him them here there now up down out smart safe careful please
    already again too more together""".split())


@functools.cache
def hero_names() -> frozenset[str]:
    """Single words a hero is called by ("haze", "geist"), for telling who a message speaks to."""
    names = set()
    for info in HEROES.values():
        words = re.findall(r"[a-z]+", info.get("game_name", info["name"]).split("(")[0].lower())
        if words and len(words[-1]) >= (3 if len(words) == 1 else 4) and words[-1] not in NUMBER_WORDS and (
                len(words) == 1 or _word_frequency().get(words[-1], 0) < 20_000_000):
            names.add(words[-1])
    return frozenset(names)


def _commas_in(sentence: str, names: frozenset[str]) -> str:
    found = list(_WORD.finditer(sentence))
    words = [m.group().lower() for m in found]
    n = len(words)
    if n < 2:
        return sentence
    after: set[int] = set()  # a comma goes after the words with these indices

    # Set phrases, longest first, each word in at most one.
    phrases, taken = [], set()
    for phrase in [*_CLOSED, ("what", "the", "hell")]:
        for a in range(n - len(phrase) + 1):
            span = range(a, a + len(phrase))
            if tuple(words[a : a + len(phrase)]) == phrase and not taken & set(span):
                phrases.append((a, a + len(phrase), phrase))
                taken |= set(span)
    for a, b, phrase in phrases:
        if b < n and (words[b] in names or words[b] in _TAGS if phrase == ("what", "the", "hell")
                      else words[b] not in _CARRIES_ON):
            after.add(b - 1)
        if a > 0 and phrase in _SET_OFF and words[a - 1] not in _NOT_BEFORE_PHRASE:
            after.add(a - 1)

    # "hello, its me"; "oh no, he's back"; "hey guys, group up"; not "bro is cooked".
    if (words[0] in _OPENERS or is_laugh(words[0])) and 0 not in taken and n >= 3 and words[1] not in _SUBJECT_NEXT:
        if (words[1] in _SECOND_OPENER or words[1] in _ADDRESSED or words[1] in names) and n >= 4:
            after.add(1)
        elif words[1] not in _SECOND_OPENER:
            after.add(0)
    # "lash, stop feeding"
    if words[0] in names and words[1] in _AFTER_NAME:
        after.add(0)

    last = n - 1
    # "you're not carrying anything, man"; not "it's me, the big rat man".
    if words[last] in _TAGS and last >= 2 and not {words[last - 1], words[last - 2]} & _NOUN_PHRASE:
        after.add(last - 1)
    # "you can't do that, lash"
    if words[last] in names and last >= 2 and words[last - 1] in _BEFORE_NAME:
        after.add(last - 1)

    for k in range(1, last):
        word, following = words[k], words[k + 1]
        if word == "but" and k >= 2:
            after.add(k - 1)
        elif word == "because" and k >= 3:
            after.add(k - 1)
        elif word in ("and", "so") and k >= 3 and following in _PRONOUNS:
            after.add(k - 1)
        elif word == "then" and k >= 2 and words[k - 1] not in _NOT_BEFORE_THEN:
            after.add(k - 1)
        elif word == "which" and k >= 2:
            after.add(k - 1)
    # "two top, one mid": call-outs one after another.
    counted = False
    for k in range(n):
        if words[k] in NUMBER_WORDS and (k == 0 or words[k - 1] not in NUMBER_WORDS):
            if counted and words[k - 1] in _PLACES:
                after.add(k - 1)
            counted = True

    out, end = [], 0
    for k in sorted(after):
        if k >= last or not sentence[found[k].end() : found[k + 1].start()].isspace():
            continue  # the end of the sentence, or punctuated already
        out.append(sentence[end : found[k].end()] + ",")
        end = found[k].end()
    return "".join(out) + sentence[end:]


def add_commas(text: str, names: frozenset[str] | None = None) -> str:
    """`text` with a comma where a speaker would pause and the typist put nothing.

        "hello its me"                      ->  "hello, its me"
        "gg wp"  (as "good game well played")  ->  "good game, well played"
        "you're not dead because ..."       ->  "you're not dead, because ..."
        "two top one mid"                   ->  "two top, one mid"

    Each sentence by itself; punctuation that is already there is kept.
    """
    names = hero_names() if names is None else names
    return "".join(_commas_in(part, names) for part in re.findall(r"[^.!?]+[.!?]*|[.!?]+", text))


def has_words(text: str) -> bool:
    """False for a message there is nothing to say of: "?", ":)", "<3"."""
    text = _EMOTICON.sub(" ", text)
    return has_starred(text) or re.search(r"[A-Za-z0-9]", text) is not None


# A letter or digit for eyes only counts with a mouth that is neither: "x)" is a face, "xp" and "83" are words.
_EMOTICON = re.compile(r"(?<!\S)(?:[:;=][\-^']?[)(\]\[DPpOo3/\\|*]+|[xX8][\-^']?[)(\]\[\\|*]+|<3+|\^\^|[oO0T;>]_+[oO0T;<])(?!\S)")
_DIGIT_WORD = re.compile(r"(?<![A-Za-z0-9])(?=[a-z0-9]*[a-z])(?=[a-z0-9]*\d)[a-z0-9]+(?![A-Za-z0-9])", re.IGNORECASE)


@functools.cache
def _english() -> SymSpell:
    """The English dictionary, loaded once for every hero."""
    spell = SymSpell(max_dictionary_edit_distance=2)
    spell.load_dictionary(str(importlib.resources.files("symspellpy") / "frequency_dictionary_en_82_765.txt"),
                          term_index=0, count_index=1)
    return spell


# Shorthand that is said in full even when some hero's lines contain the
# letters ("OK" in a subtitle does not make "ok" a word to shout).
_ALWAYS_SHORTHAND = frozenset({"ok", "gg", "ty", "vs"})
# Letters written onto a number: said as below, or else as the letters they are.
_GLUED = {"lvl": "level", "vs": "versus", "dmg": "damage", "s": "seconds", "sec": "seconds",
          "secs": "seconds", "min": "minutes", "mins": "minutes"}
# How common a word must be before two swapped letters are taken for it ("teh").
_VERY_COMMON = 100_000_000


@dataclass
class Corrected:
    text: str
    changes: list[tuple[str, str]] = field(default_factory=list)  # (typed, spoken)


class ChatNormalizer:
    """Chat as typed -> the words to say.

    `game_words` are words the hero actually says in the game ("crumbum",
    "Infernus", "ult"). They are never changed, and a typo in a long word is
    pulled toward them ("crumbun" -> "crumbum") in preference to ordinary
    English.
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

        def said(typed: str, spoken: str) -> str:
            if spoken.lower() != typed.lower():
                changes.append((typed, spoken))
            return spoken

        text = mark(_EMOTICON.sub(" ", text))
        text = re.sub(r"\s+", " ", re.sub(r"\*{2,}", " ", text)).strip()
        text = re.sub(r"\s+([,.!?])", r"\1", text)  # "got me :)" leaves no space before the full stop
        # "m8", "n1": before anything takes the digits for a number.
        text = _DIGIT_WORD.sub(lambda m: said(m.group(), SHORTHAND.get(m.group().lower(), m.group())), text)

        def fix(match: re.Match[str]) -> str:
            typed = match.group()
            before, after = text[: match.start()][-1:], text[match.end() :][:1]
            if before and before in MARKS:
                return typed  # to be bleeped: already the word it should be
            if before.isdigit() or after.isdigit():
                # "3k", "1v3", "x2", "2nd": part of how the number is written.
                return said(typed, _GLUED.get(typed.lower(), typed))
            if not typed.isupper() and not typed[1:].islower() and len(typed) > 1:
                typed = typed[0] + typed[1:].lower()  # "ooF", "SHut": a slip of the shift key
            return said(match.group(), self._fix_word(typed))

        text = _TOKEN.sub(fix, text)
        text = spell_numbers(text, changes)
        return Corrected(add_commas(text), changes)

    def _fix_word(self, word: str) -> str:
        lower = word.lower()
        if lower in SHORTHAND and (lower not in self._game_words or lower in _ALWAYS_SHORTHAND):
            return SHORTHAND[lower]
        if lower in self._game_words:
            return word
        if is_laugh(lower):
            return SPOKEN_LAUGH
        if unstretch(lower) != lower:  # "noooo": speakable() cuts it back to "no"
            return word
        if lower in self._english.words or "'" in word or len(word) < 3 or lower in SLANG:
            return word
        if lower.endswith("in") and lower + "g" in self._english.words:
            return word + "g"  # "cookin": the front end guesses at these
        if self._inflected_game_word(lower):
            return word  # "ulting", "parrying"
        if len(word) < 7:
            # A short unknown word in chat is slang or a name far more often
            # than a typo ("sus", "chud", "breh" against "teh"), and fixing it
            # puts a different word in the speaker's mouth. Only two letters
            # the wrong way round in a very common word are put right.
            hits = [hit for hit in self._english.lookup(lower, Verbosity.CLOSEST, max_edit_distance=1)
                    if sorted(hit.term) == sorted(lower) and hit.count >= _VERY_COMMON]
            if not hits:
                return word
            fixed = max(hits, key=lambda hit: hit.count).term
            return fixed.capitalize() if word[0].isupper() else fixed
        hits = [hit for spell in (self._english, self._game)
                for hit in spell.lookup(lower, Verbosity.CLOSEST, max_edit_distance=2)]
        if not hits:
            return word  # unknown and nothing close: leave it for the TTS front end
        closest = min(hit.distance for hit in hits)
        hits = [hit for hit in hits if hit.distance == closest]
        fixed = min(hits, key=lambda hit: self._rank(lower, hit.term, hit.count)).term
        return fixed.capitalize() if word[0].isupper() else fixed

    def _inflected_game_word(self, lower: str) -> bool:
        """True for a game word with an ending the game never says it with ("ult" -> "ulting")."""
        for ending in ("ing", "ed", "es", "ers", "er", "s", "d", "in"):
            stem = lower[: -len(ending)]
            if lower.endswith(ending) and len(stem) >= 3 and (
                    stem in self._game_words or stem + "e" in self._game_words
                    or (len(stem) >= 4 and stem[-1] == stem[-2] and stem[:-1] in self._game_words)):
                return True
        return False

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

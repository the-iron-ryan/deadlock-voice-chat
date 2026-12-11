"""Reading an extracted hero dataset (see extract.py) and splitting it."""

from __future__ import annotations

import functools
import hashlib
import importlib.resources
import itertools
import json
import re
from pathlib import Path

from .paths import DATA_DIR, MODELS_DIR

# Initialisms the game says letter by letter. Written in capitals they are not
# shouting, and the TTS front end spells capitalised words out, which is right.
# The short ones are listed because they are also ordinary words ("us", "id").
INITIALISMS = {"OSIC", "US", "ID", "PC", "LA"}

# A short word in capitals is taken for an ordinary word stressed ("NO",
# "morality IS subjective") when it is at least this common in English;
# rarer ones ("EPA", "PO", "ETS") are initialisms and stay.
_COMMON_WORD = 40_000_000
_CAPITAL_WORD = re.compile(r"[A-Z][A-Z']*")


def dataset_dir(hero: str) -> Path:
    return DATA_DIR / "dataset" / hero


def load_manifest(hero: str) -> list[dict]:
    """Return the hero's clips: id, wav (absolute Path), text, category, duration_s.

    Each clip also gets `tts_text`, the transcript as the TTS model should see
    it, and `arousal`, how forcefully it is delivered (z-score, or None). Both
    come from measuring the recordings: prosody.build_labels when the hero
    was trained here, or else the delivery.json that comes with a downloaded
    voice (the same measurements, as made where it was trained). With
    neither, `tts_text` is just the subtitle with its punctuation cleaned up.
    """
    root = dataset_dir(hero)
    manifest = root / "manifest.jsonl"
    if not manifest.is_file():
        raise FileNotFoundError(f"{manifest} missing - run `dlv-extract --hero {hero}` first")
    labels_path = root / "labels.json"
    delivery_path = MODELS_DIR / hero / "delivery.json"
    labels, delivery = {}, {}
    if labels_path.is_file():
        labels = json.loads(labels_path.read_text(encoding="utf-8"))
    elif delivery_path.is_file():
        delivery = json.loads(delivery_path.read_text(encoding="utf-8"))
    clips = []
    with manifest.open(encoding="utf-8") as f:
        for line in f:
            clip = json.loads(line)
            clip["wav"] = root / clip["wav"]
            label = labels.get(clip["id"], {})
            measured = delivery.get(clip["id"])
            if measured:
                clip["tts_text"] = punctuate(speakable(clip["text"]), measured["marks"])
                clip["arousal"] = measured["arousal"]
            else:
                clip["tts_text"] = label.get("text") or speakable(clip["text"])
                clip["arousal"] = label.get("arousal")
            clips.append(clip)
    return clips


def load_sounds(hero: str) -> dict[str, dict]:
    """The hero's wordless clips ("<laughs>", "*sigh*") by id: wav (absolute Path), sound, ..."""
    root = dataset_dir(hero)
    path = root / "sounds.jsonl"
    if not path.is_file():
        return {}
    sounds = {}
    with path.open(encoding="utf-8") as f:
        for line in f:
            clip = json.loads(line)
            clip["wav"] = root / clip["wav"]
            sounds[clip["id"]] = clip
    return sounds


def load_game_terms(min_heroes: int = 3) -> set[str]:
    """Lower-case words the game as a whole uses (see extract.write_game_terms).

    Hero names, item names, and anything at least `min_heroes` different
    heroes say: the common vocabulary, as opposed to one hero's own.
    """
    path = DATA_DIR / "game_terms.json"
    if not path.is_file():
        return set()
    terms = json.loads(path.read_text(encoding="utf-8"))
    names = " ".join([*terms["heroes"].values(), *terms["items"]]).lower()
    return set(re.findall(r"[a-z]+(?:'[a-z]+)*", names)) | {
        word for word, heroes in terms["spoken"].items() if heroes >= min_heroes
    }


def load_cast_counts() -> dict[str, int]:
    """Word -> how many different heroes say it (empty if dlv-extract has not written it)."""
    path = DATA_DIR / "game_terms.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))["spoken"]


@functools.cache
def _word_frequency() -> dict[str, int]:
    """English words and how common they are (the spell checker's dictionary)."""
    path = importlib.resources.files("symspellpy") / "frequency_dictionary_en_82_765.txt"
    with path.open(encoding="utf-8") as f:
        return {word: int(count) for word, count in (line.split() for line in f)}


_STRETCH = re.compile(r"([A-Za-z])\1{2,}")


def unstretch(word: str) -> str:
    """Cut stretched letters back to a real word: "noooo" -> "no", "cooool" -> "cool".

    The TTS front end reads "yeahhhh" as "yeah, aitch, aitch, aitch". Each
    run of three or more of a letter becomes one or two of it, whichever
    spells the commonest real word; failing that, one.
    """
    runs = list(_STRETCH.finditer(word))
    if not runs or len(runs) > 4:
        return word

    def rebuilt(lengths: tuple[int, ...]) -> str:
        out, end = [], 0
        for run, length in zip(runs, lengths):
            out.append(word[end : run.start()] + run.group(1) * length)
            end = run.end()
        return "".join(out) + word[end:]

    frequency = _word_frequency()
    options = [rebuilt(lengths) for lengths in itertools.product((1, 2), repeat=len(runs))]
    return max(options, key=lambda option: frequency.get(option.lower(), 0))


def _is_initialism(word: str) -> bool:
    """("OSIC's" arrives as "OSIC'": the possessive s is lower case.)"""
    return word.strip("'") in INITIALISMS


def _is_common(word: str) -> bool:
    """A real word of two or three letters; one letter is "I" or "A" starting a sentence."""
    return len(word) > 1 and _word_frequency().get(word.lower(), 0) >= _COMMON_WORD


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
    text = re.sub(r"[A-Za-z]+", lambda m: unstretch(m.group()), text)

    shouted = False
    letters = [c for c in text if c.isalpha()]
    if len(letters) > 1 and all(c.isupper() for c in letters):
        text = re.sub(_CAPITAL_WORD, lambda w: w.group() if _is_initialism(w.group()) else w.group().lower(), text)
        text, shouted = text[:1].upper() + text[1:], True
    else:
        # Capitals inside an ordinary sentence. A long capital word or a run
        # of them is shouting. A lone short one is either a common word
        # stressed ("I said NO"), which is said as the word, or an initialism
        # ("EPA", "TJ"), which stays and is spelled out.
        def lower(match: re.Match[str]) -> str:
            nonlocal shouted
            words = [w.strip("'") for w in _CAPITAL_WORD.findall(match.group())]
            sayable = [w for w in words if not _is_initialism(w) and (len(w) >= 4 or _is_common(w))]
            if sum(len(w) for w in sayable) >= 4:
                shouted = True
            return _CAPITAL_WORD.sub(
                lambda w: w.group().lower() if w.group().strip("'") in sayable else w.group(),
                match.group(),
            )

        text = re.sub(r"\b[A-Z][A-Z']*(?:[\s,]+[A-Z][A-Z']*)*\b", lower, text)

    text = re.sub(r"\s+", " ", text).strip()
    if text and text[-1] not in ".!?":
        text += "!" if shouted else "."
    elif shouted and text.endswith("."):
        text = text[:-1] + "!"
    return text


_SPOKEN_WORD = re.compile(r"[A-Za-z']+")

# What a delivery mark puts between two words; "=" leaves what is written.
_BETWEEN = {" ": " ", ",": ", ", ".": ". "}


def word_spans(text: str) -> list[tuple[int, int]]:
    """Where each spoken word of `text` starts and ends."""
    return [m.span() for m in _SPOKEN_WORD.finditer(text) if m.group().strip("'")]


def punctuate(text: str, marks: str | None) -> str:
    """`text` with its punctuation rewritten to `marks`, one character per word.

    Every character but the last says what follows that word: " " nothing,
    "," a short pause, "." a long one, "=" whatever is written. The last is
    how the line ends: "!", "." or "=". This is a clip's measured delivery
    (prosody.delivery) recorded without its words, which is what lets a
    published voice say how its training lines were labelled.

    Text whose word count does not match the marks is returned as it is: the
    line could not be measured, or the subtitle has changed since it was.
    """
    spans = word_spans(text)
    if marks is None or not spans or len(marks) != len(spans):
        return text
    out = [text[: spans[0][1]]]
    for k in range(1, len(spans)):
        written = text[spans[k - 1][1] : spans[k][0]]
        out.append(_BETWEEN.get(marks[k - 1], written) + text[spans[k][0] : spans[k][1]])
    ending = text[spans[-1][1] :].strip() if marks[-1] == "=" else marks[-1]
    return "".join(out) + (ending or ".")

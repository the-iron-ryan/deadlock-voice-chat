"""Reading an extracted hero dataset (see extract.py), splitting it, and the text rules it shares with chat."""

from __future__ import annotations

import functools
import hashlib
import importlib.resources
import itertools
import re
from pathlib import Path
from typing import TypedDict

from . import config
from .files import read_json, read_jsonl
from .paths import DATA_DIR, MODELS_DIR

SETTINGS = config.load("release")["dataset"]
INITIALISMS: set[str] = set(config.words(SETTINGS["initialisms"]))
COMMON_WORD_FREQUENCY: int = SETTINGS["common_word_frequency"]
HOLDOUT_ONE_IN: int = SETTINGS["holdout_one_in"]
SHARED_WORD_MIN_HEROES: int = SETTINGS["shared_word_min_heroes"]

GAME_TERMS_FILE: Path = DATA_DIR / "game_terms.json"

WORD: re.Pattern[str] = re.compile(r"[a-z]+(?:'[a-z]+)*")
CAPITAL_WORD: re.Pattern[str] = re.compile(r"[A-Z][A-Z']*")
STRETCHED_LETTER: re.Pattern[str] = re.compile(r"([A-Za-z])\1{2,}")
SPOKEN_WORD: re.Pattern[str] = re.compile(r"[A-Za-z']+")

# What a delivery mark puts between two words; "=" leaves what is written.
MARK_SEPARATORS: dict[str, str] = {" ": " ", ",": ", ", ".": ". "}


class ManifestRow(TypedDict, total=False):
    """A clip as extract.py writes it to manifest.jsonl or sounds.jsonl.

    A wordless clip has `sound` and no `text`; a spoken one has `text`, and
    `sound` as well only when a sound is made within the line.
    """

    id: str
    wav: str
    text: str
    raw_text: str
    category: str
    duration_s: float
    sound: str


class Clip(TypedDict, total=False):
    """A clip as it is loaded: a manifest row with its wav as an absolute path.

    `tts_text` and `arousal` are added to spoken clips by `load_manifest`.
    """

    id: str
    wav: Path
    text: str
    raw_text: str
    category: str
    duration_s: float
    sound: str
    tts_text: str
    arousal: float | None


class GameTerms(TypedDict):
    """The contents of data/game_terms.json (see extract.write_game_terms)."""

    heroes: dict[str, str]
    items: list[str]
    spoken: dict[str, int]


def dataset_dir(hero: str) -> Path:
    """The folder a hero's extracted clips and their measurements are kept in."""
    return DATA_DIR / "dataset" / hero


def load_clips(root: Path, name: str, missing_ok: bool = False) -> list[Clip]:
    """Read one of a dataset's clip lists, with each wav made an absolute path.

    A list that is not there raises `FileNotFoundError`, or is empty with `missing_ok`.
    """
    clips: list[Clip] = []
    for row in read_jsonl(root / name, missing_ok=missing_ok):
        row["wav"] = root / row["wav"]
        clips.append(row)
    return clips


def load_manifest(hero: str) -> list[Clip]:
    """Return the hero's spoken clips: id, wav (absolute Path), text, category, duration_s.

    Each clip also gets `tts_text`, the transcript as the TTS model should see
    it, and `arousal`, how forcefully it is delivered (z-score, or None). Both
    come from measuring the recordings: prosody.build_labels when the hero
    was trained here, or else the delivery.json that comes with a downloaded
    voice (the same measurements, as made where it was trained). With
    neither, `tts_text` is just the subtitle with its punctuation cleaned up.

    Raises
    ------
    FileNotFoundError
        If the hero's lines have not been extracted yet.
    """
    root = dataset_dir(hero)
    if not (root / "manifest.jsonl").is_file():
        raise FileNotFoundError(f"{root / 'manifest.jsonl'} missing - run `dlv-extract --hero {hero}` first")
    labels_path = root / "labels.json"
    labels: dict[str, dict] = {}
    delivery: dict[str, dict] = {}
    # Either file may be missing, but a damaged one raises: unlabelled text must never stand in for it.
    if labels_path.is_file():  # measured here, which wins over what came with a download
        labels = read_json(labels_path, {})
    else:
        delivery = read_json(MODELS_DIR / hero / "delivery.json", {})
    clips = load_clips(root, "manifest.jsonl")
    for clip in clips:
        label = labels.get(clip["id"], {})
        measured = delivery.get(clip["id"])
        if measured:
            clip["tts_text"] = punctuate(speakable(clip["text"]), measured["marks"])
            clip["arousal"] = measured["arousal"]
        else:
            clip["tts_text"] = label.get("text") or speakable(clip["text"])
            clip["arousal"] = label.get("arousal")
    return clips


def load_sounds(hero: str) -> dict[str, Clip]:
    """The hero's wordless clips ("<laughs>", "*sigh*") by id: wav (absolute Path), sound, ...

    A hero with no such clips has no sounds.jsonl, and gets an empty dict.
    """
    return {clip["id"]: clip for clip in load_clips(dataset_dir(hero), "sounds.jsonl", missing_ok=True)}


def read_game_terms() -> GameTerms | None:
    """The vocabulary of the whole game, or None if `dlv-extract` has not written it.

    A file that is there but damaged raises `ValueError`.
    """
    return read_json(GAME_TERMS_FILE)


def load_game_terms(min_heroes: int = SHARED_WORD_MIN_HEROES) -> set[str]:
    """Lower-case words the game as a whole uses (see extract.write_game_terms).

    Hero names, item names, and anything at least `min_heroes` different
    heroes say: the common vocabulary, as opposed to one hero's own.
    """
    terms = read_game_terms()
    if not terms:
        return set()
    names = " ".join([*terms["heroes"].values(), *terms["items"]]).lower()
    return set(WORD.findall(names)) | {
        word for word, heroes in terms["spoken"].items() if heroes >= min_heroes
    }


def load_cast_counts() -> dict[str, int]:
    """Word -> how many different heroes say it (empty if dlv-extract has not written it)."""
    terms = read_game_terms()
    return terms["spoken"] if terms else {}


@functools.cache
def word_frequency() -> dict[str, int]:
    """English words and how common they are (the spell checker's dictionary)."""
    path = importlib.resources.files("symspellpy") / "frequency_dictionary_en_82_765.txt"
    with path.open(encoding="utf-8") as f:
        return {word: int(count) for word, count in (line.split() for line in f)}


def unstretch(word: str) -> str:
    """Cut stretched letters back to a real word: "noooo" -> "no", "cooool" -> "cool".

    The TTS front end reads "yeahhhh" as "yeah, aitch, aitch, aitch". Each
    run of three or more of a letter becomes one or two of it, whichever
    spells the commonest real word; failing that, one.
    """
    runs = list(STRETCHED_LETTER.finditer(word))
    if not runs or len(runs) > 4:
        return word

    def rebuilt(lengths: tuple[int, ...]) -> str:
        out, end = [], 0
        for run, length in zip(runs, lengths):
            out.append(word[end : run.start()] + run.group(1) * length)
            end = run.end()
        return "".join(out) + word[end:]

    frequency = word_frequency()
    options = [rebuilt(lengths) for lengths in itertools.product((1, 2), repeat=len(runs))]
    return max(options, key=lambda option: frequency.get(option.lower(), 0))


def is_initialism(word: str) -> bool:
    """Whether a capital word is one of INITIALISMS ("OSIC's" arrives as "OSIC'": its s is lower case)."""
    return word.strip("'") in INITIALISMS


def is_common_word(word: str) -> bool:
    """Whether a short capital word is a common English one; a single letter is "I" or "A" and is not."""
    return len(word) > 1 and word_frequency().get(word.lower(), 0) >= COMMON_WORD_FREQUENCY


def is_holdout(clip_id: str) -> bool:
    """True for the ~2.5% of clips kept out of training, for judging the model.

    Decided by a hash of the id, so the split is stable across re-extractions
    and game updates that add lines.
    """
    return int(hashlib.sha1(clip_id.encode()).hexdigest(), 16) % HOLDOUT_ONE_IN == 0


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
        text = CAPITAL_WORD.sub(lambda w: w.group() if is_initialism(w.group()) else w.group().lower(), text)
        text, shouted = text[:1].upper() + text[1:], True
    else:
        # Capitals inside an ordinary sentence. A long capital word or a run
        # of them is shouting. A lone short one is either a common word
        # stressed ("I said NO"), which is said as the word, or an initialism
        # ("EPA", "TJ"), which stays and is spelled out.
        def lower(match: re.Match[str]) -> str:
            nonlocal shouted
            words = [w.strip("'") for w in CAPITAL_WORD.findall(match.group())]
            sayable = [w for w in words if not is_initialism(w) and (len(w) >= 4 or is_common_word(w))]
            if sum(len(w) for w in sayable) >= 4:
                shouted = True
            return CAPITAL_WORD.sub(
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


def word_spans(text: str) -> list[tuple[int, int]]:
    """Where each spoken word of `text` starts and ends."""
    return [m.span() for m in SPOKEN_WORD.finditer(text) if m.group().strip("'")]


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
        out.append(MARK_SEPARATORS.get(marks[k - 1], written) + text[spans[k][0] : spans[k][1]])
    ending = text[spans[-1][1] :].strip() if marks[-1] == "=" else marks[-1]
    return "".join(out) + (ending or ".")

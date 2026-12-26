"""Relabel training transcripts so punctuation matches how each line is delivered.

The game's subtitles punctuate for readers, not for timing: measured on the
recordings (scripts/gsv_prosody.py), a comma ranges from no pause at all to
half a second, and "!" only loosely tracks how forcefully a line is said. A
model trained on that learns that punctuation means little. So before
training, each mark is made to agree with the recording:

    ,   a real short pause          !   measurably forceful delivery
    .   a real long pause           ?   left as written

Then typing a comma, a period or an exclamation mark in chat gets what it says.
The thresholds, and the measurements behind them, are in config/prosody.yaml.
"""

from __future__ import annotations

import json
import math
import statistics
from collections.abc import Callable
from typing import Any, TypedDict

from . import config
from .dataset import dataset_dir, load_manifest, punctuate, speakable, word_spans
from .files import read_jsonl, write_json, write_jsonl
from .paths import SCRIPTS_DIR

SETTINGS: dict[str, Any] = config.load("prosody")

# Seconds of silence between two words.
SPOKEN_THROUGH: float = SETTINGS["pauses"]["spoken_through_seconds"]  # a written comma with less was not a pause
SHORT_PAUSE: float = SETTINGS["pauses"]["short_seconds"]  # unmarked silence this long earns a comma
LONG_PAUSE: float = SETTINGS["pauses"]["long_seconds"]  # silence this long is a full stop, whatever was written

# Arousal is a z-score (see `arousal_scale`). From FORCEFUL up a line gets "!",
# from CALM down it gets ".", and in between the subtitle's own mark stands.
FORCEFUL: float = SETTINGS["arousal"]["forceful"]
CALM: float = SETTINGS["arousal"]["calm"]

# What the cast does on average, for a hero in whose few lines a kind of gap never occurs.
TYPICAL_GAPS: dict[str, float] = SETTINGS["typical_gap_seconds"]

# The mark that dataset.punctuate takes for what is to stand between two words.
MARK_FOR: dict[str, str] = {" ": " ", ", ": ",", ". ": "."}


class AlignedWord(TypedDict):
    """One word of a clip, with the seconds at which it begins and ends."""

    w: str
    start: float
    end: float


class Measurement(TypedDict, total=False):
    """One clip as scripts/gsv_prosody.py measured it; that script fixes the field names."""

    id: str
    norm_text: str
    words: list[AlignedWord]
    f0_median: float | None  # None for a growl or a rasp, which has no pitch
    tilt_db: float


class Label(TypedDict):
    """A clip's relabelled text and how forcefully it is delivered, as kept in labels.json."""

    text: str
    arousal: float | None


class Delivery(TypedDict):
    """A clip's label without its words: the marks for dataset.punctuate, and its arousal."""

    marks: str | None
    arousal: float | None


class Profile(TypedDict):
    """How a hero really speaks, measured over their clips.

    Attributes
    ----------
    clips, unaligned : int
        How many clips were measured, and in how many the words could not be found.
    gap_unmarked, gap_comma, gap_stop : float
        The median silence between two words, by what is written there.
    arousal_calm, arousal_exclaimed : float
        The median arousal of the lines relabelled "." and "!".
    arousal_exclaimed_p90, arousal_max : float
        How forceful the forceful lines get.
    rate : float
        The median letters per second, pauses included.
    glitch_rate : float
        A three-word stretch faster than this is not speech the hero produces:
        98.5% of the real clips stay under it.
    """

    clips: int
    unaligned: int
    gap_unmarked: float
    gap_comma: float
    gap_stop: float
    arousal_calm: float
    arousal_exclaimed: float
    arousal_exclaimed_p90: float
    arousal_max: float
    rate: float
    glitch_rate: float


Scorer = Callable[[Measurement], float | None]


def measure(hero: str) -> None:
    """Force-align and measure every clip of `hero`, which takes a few minutes on the GPU.

    The work is done by scripts/gsv_prosody.py in the GPT-SoVITS environment,
    which writes data/dataset/<hero>/prosody.jsonl.
    """
    from .gsv import run_script

    root = dataset_dir(hero)
    write_jsonl(root / "prosody_in.jsonl", (
        {"id": clip["id"], "wav": str(clip["wav"]), "text": speakable(clip["text"])} for clip in load_manifest(hero)))
    run_script(str(SCRIPTS_DIR / "gsv_prosody.py"), str(root / "prosody_in.jsonl"), str(root / "prosody.jsonl"))


def load_measurements(hero: str) -> list[Measurement]:
    """What `measure` found for each clip of the hero; `FileNotFoundError` if nothing was measured."""
    return read_jsonl(dataset_dir(hero) / "prosody.jsonl")


def load_labels(hero: str) -> dict[str, Label]:
    """The labels `build_labels` wrote for the hero, by clip id.

    Raises
    ------
    FileNotFoundError
        If the hero has not been labelled yet.
    ValueError
        If labels.json is damaged.
    """
    # Read with json, not files.read_json: missing labels must fail, never pass for none.
    return json.loads((dataset_dir(hero) / "labels.json").read_text(encoding="utf-8"))


def arousal_scale(items: list[Measurement]) -> Scorer:
    """Fit a scorer for how forcefully a clip is delivered, from a speaker's real clips.

    The score is a z-score within the speaker: the average of two standardised
    cues, pitch (log median F0) and spectral tilt (the share of energy above
    2 kHz, which rises with vocal effort). Loudness is useless here because
    game audio is level-normalised. Growls and rasps have no pitch to measure
    and are often a speaker's most forceful lines, so they are scored on tilt
    alone.

    Returns
    -------
    Scorer
        A function from a measured clip to its score, or None where the clip
        has no measurements. It can be applied to synthesised audio to compare
        it on the same scale.
    """
    measured = [i for i in items if i.get("f0_median")]
    pitch = [math.log(i["f0_median"]) for i in measured]
    tilt = [i["tilt_db"] for i in measured]
    pitch_mean, pitch_sd = statistics.mean(pitch), statistics.pstdev(pitch)
    tilt_mean, tilt_sd = statistics.mean(tilt), statistics.pstdev(tilt)

    def score(item: Measurement) -> float | None:
        if item.get("tilt_db") is None:
            return None
        effort = (item["tilt_db"] - tilt_mean) / tilt_sd
        if not item.get("f0_median"):
            return effort
        return ((math.log(item["f0_median"]) - pitch_mean) / pitch_sd + effort) / 2

    return score


def word_gaps(item: Measurement) -> list[tuple[str, float]]:
    """The text between each two words of an aligned clip, with the seconds of silence between them.

    Empty when the alignment and the text disagree on the number of words.
    """
    text = item["norm_text"]
    spans = word_spans(text)
    words = item["words"]
    if len(spans) != len(words):
        return []
    return [
        (text[spans[k - 1][1] : spans[k][0]], words[k]["start"] - words[k - 1]["end"])
        for k in range(1, len(spans))
    ]


def delivery(item: Measurement, arousal: float | None) -> str | None:
    """How a clip is delivered, as marks for dataset.punctuate: one for each word.

    None when the alignment and the text disagree; the line is then left as
    written.
    """
    text = item["norm_text"]
    spans = word_spans(text)
    if len(spans) != len(item["words"]) or not spans:
        return None

    marks: list[str] = []
    for between, gap in word_gaps(item):
        mark = "="
        if not any(stop in between for stop in ".!?"):
            if gap >= LONG_PAUSE:
                mark = "."
            elif "," in between:
                if gap < SPOKEN_THROUGH:
                    mark = " "
            elif gap >= SHORT_PAUSE:
                mark = ","
        marks.append(mark)

    ending = "="
    if "?" not in text[spans[-1][1] :] and arousal is not None:
        if arousal >= FORCEFUL:
            ending = "!"
        elif arousal <= CALM:
            ending = "."
    return "".join(marks) + ending


def build_labels(hero: str) -> dict[str, Label]:
    """Relabel every measured clip of the hero and write the result to data/dataset/<hero>/labels.json."""
    items = load_measurements(hero)
    score = arousal_scale(items)
    labels: dict[str, Label] = {}
    for item in items:
        arousal = score(item)
        labels[item["id"]] = {"text": punctuate(item["norm_text"], delivery(item, arousal)), "arousal": arousal}
    write_json(dataset_dir(hero) / "labels.json", labels)
    return labels


def marks_between(plain: str, labelled: str) -> str | None:
    """The marks with which dataset.punctuate turns `plain` into `labelled`.

    None when the two differ by more than punctuate can write.
    """
    spans, new = word_spans(plain), word_spans(labelled)
    if not spans or len(spans) != len(new):
        return None
    marks: list[str] = []
    for k in range(1, len(spans)):
        written = plain[spans[k - 1][1] : spans[k][0]]
        wanted = labelled[new[k - 1][1] : new[k][0]]
        marks.append("=" if wanted == written else MARK_FOR.get(wanted, "#"))
    ending = labelled[new[-1][1] :]
    kept = plain[spans[-1][1] :].strip() or "."
    marks.append("=" if ending == kept else ending if ending in ("!", ".") else "#")
    return "".join(marks) if punctuate(plain, "".join(marks)) == labelled else None


def bare_letters(word: str) -> str:
    """A word's letters alone, in lower case, by which a written word and a spoken one are compared."""
    return word.replace("'", "").lower()


def written_marks(written: str, normalised: str, marks: str | None) -> str | None:
    """`marks` for a line's `normalised` text, regrouped onto the words as `written`.

    The TTS front end's normaliser splits some written words in two
    ("McGinnis" becomes "Mc Ginnis"). A mark inside such a word has nowhere
    to go and is dropped. None when the two texts do not spell the same
    letters (a number written in digits): the line then stays as written.
    """
    spoken = [normalised[a:b] for a, b in word_spans(normalised)]
    if marks is None or len(marks) != len(spoken):
        return None
    out: list[str] = []
    k = 0
    for a, b in word_spans(written):
        want, have = bare_letters(written[a:b]), ""
        while len(have) < len(want) and k < len(spoken):
            have += bare_letters(spoken[k])
            k += 1
        if have != want:
            return None
        out.append(marks[k - 1])
    return "".join(out) if out and k == len(spoken) else None


def build_delivery(hero: str) -> dict[str, Delivery]:
    """The hero's labels without their words, by clip id.

    This is what a voice is published with (see weights.py). Someone who has
    the game's subtitles gets the labels back with dataset.punctuate; nobody
    else gets any text. It is read off labels.json, the labels the model was
    trained on, and not measured again: those are what the hero's settings
    were tuned against, and the thresholds have moved since the first heroes.
    """
    labels = load_labels(hero)
    normalised = {i["id"]: i["norm_text"] for i in load_measurements(hero)}
    built: dict[str, Delivery] = {}
    for clip in load_manifest(hero):
        label = labels.get(clip["id"])
        if label is None:
            continue
        marks = None
        if clip["id"] in normalised:
            norm = normalised[clip["id"]]
            marks = written_marks(speakable(clip["text"]), norm, marks_between(norm, label["text"]))
        built[clip["id"]] = {"marks": marks, "arousal": label["arousal"]}
    return built


def rate(item: Measurement) -> float | None:
    """Letters per second from the first word to the last, pauses included; None under three words."""
    words = item["words"]
    if len(words) < 3 or words[-1]["end"] <= words[0]["start"]:
        return None
    return sum(len(w["w"]) for w in words) / (words[-1]["end"] - words[0]["start"])


def slower_lines(hero: str, share: float) -> set[str]:
    """Ids of the lines no faster than `share` of the hero's lines are, and of those too short to rate.

    What the prosody half of a fast talker is trained on when the hero's
    settings give them `train_slowest`: their unhurried delivery.
    """
    paces = {i["id"]: rate(i) for i in load_measurements(hero)}
    rated = sorted(pace for pace in paces.values() if pace is not None)
    limit = rated[min(len(rated) - 1, int(len(rated) * share))]
    return {clip_id for clip_id, pace in paces.items() if pace is None or pace <= limit}


def fastest_stretch(item: Measurement) -> float:
    """Letters per second over the fastest three consecutive words of an aligned clip."""
    words = item["words"]
    best = 0.0
    for k in range(len(words) - 2):
        window = words[k : k + 3]
        seconds = max(window[-1]["end"] - window[0]["start"], 0.01)
        best = max(best, sum(len(w["w"]) for w in window) / seconds)
    return best


def quantile(values: list[float], q: float) -> float:
    """The value below which the share `q` of `values` lies, taken from the values themselves."""
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def profile(hero: str) -> Profile:
    """How the hero really speaks, from the measured clips: the yardstick for synthesis."""
    items = load_measurements(hero)
    score = arousal_scale(items)
    labels = load_labels(hero)

    gaps: dict[str, list[float]] = {"unmarked": [], "comma": [], "stop": []}
    for item in items:
        for between, gap in word_gaps(item):
            kind = "stop" if any(m in between for m in ".!?") else "comma" if "," in between else "unmarked"
            gaps[kind].append(gap)

    by_mark: dict[str, list[float]] = {".": [], "!": []}
    for item in items:
        arousal, mark = score(item), labels[item["id"]]["text"][-1:]
        if arousal is not None and mark in by_mark:
            by_mark[mark].append(arousal)

    rates = [r for r in map(rate, items) if r is not None]
    return {
        "clips": len(items),
        "unaligned": sum(not word_gaps(i) and len(i["words"]) != 1 for i in items),
        "gap_unmarked": statistics.median(gaps["unmarked"] or [TYPICAL_GAPS["unmarked"]]),
        "gap_comma": statistics.median(gaps["comma"] or [TYPICAL_GAPS["comma"]]),
        "gap_stop": statistics.median(gaps["stop"] or [TYPICAL_GAPS["stop"]]),
        "arousal_calm": statistics.median(by_mark["."]),
        "arousal_exclaimed": statistics.median(by_mark["!"]),
        "arousal_exclaimed_p90": quantile(by_mark["!"], 0.9),
        "arousal_max": quantile([a for a in map(score, items) if a is not None], 0.995),
        "rate": statistics.median(rates),
        "glitch_rate": quantile([fastest_stretch(i) for i in items if len(i["words"]) >= 3], 0.985),
    }

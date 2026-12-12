"""Relabel training transcripts so punctuation matches how each line is delivered.

The game's subtitles punctuate for readers, not for timing. Measured on Rat
King (scripts/gsv_prosody.py): words with nothing between them sit 0.08 s
apart and a period is a 0.56 s pause, but commas range from no pause at all to
half a second, and "!" only loosely tracks how forcefully a line is said.
Other heroes differ in pace (Vyper's full stop is 0.32 s, Drifter's 0.78 s)
but not in this: their commas are just as unreliable.

A model trained on that learns that punctuation means little. So before
training, each mark is made to agree with the recording:

    ,   a real short pause          !   measurably forceful delivery
    .   a real long pause           ?   left as written

Then typing a comma, a period or an exclamation mark in chat gets what it says.
"""

from __future__ import annotations

import json
import math
import statistics

from .dataset import dataset_dir, load_manifest, punctuate, speakable, word_spans

# Seconds of silence between two words. From Rat King's measured
# distributions: unpunctuated gaps are under 0.16 s nine times in ten; sentence
# breaks have a median of 0.56 s and are over 0.38 s three times in four.
#
# A written comma survives only where there is a pause you can hear. That
# threshold started at 0.08 s (Rat King, whose commas then came out at 0.22 s).
# Fast talkers showed it was too low: more than half of Vyper's commas sat
# between 0.08 and 0.15 s, and her model learned that a comma is next to
# nothing (0.07 s). Unwritten pauses are only promoted to a comma from 0.25 s:
# below that, the closure of a "k" or "t" can pass for a pause.
SPOKEN_THROUGH = 0.15  # a written comma with less than this was not a pause
SHORT_PAUSE = 0.25  # unmarked silence this long earns a comma
LONG_PAUSE = 0.45  # silence this long is a full stop, whatever was written

# Arousal is a z-score (see `arousal_scale`). Above FORCEFUL a line gets "!",
# below CALM it gets ".", and in between the subtitle's own mark stands.
FORCEFUL = 0.5
CALM = 0.0


def measure(hero: str) -> None:
    """Force-align and measure every clip of `hero` (a few minutes on the GPU).

    Writes data/dataset/<hero>/prosody.jsonl via scripts/gsv_prosody.py, which
    runs in the GPT-SoVITS environment.
    """
    from .dataset import load_manifest, speakable
    from .gsv import _run
    from .paths import PROJECT_ROOT

    root = dataset_dir(hero)
    with (root / "prosody_in.jsonl").open("w", encoding="utf-8") as f:
        for clip in load_manifest(hero):
            f.write(json.dumps({"id": clip["id"], "wav": str(clip["wav"]),
                                "text": speakable(clip["text"])}) + "\n")
    _run(str(PROJECT_ROOT / "scripts" / "gsv_prosody.py"),
         str(root / "prosody_in.jsonl"), str(root / "prosody.jsonl"))


def load_measurements(hero: str) -> list[dict]:
    path = dataset_dir(hero) / "prosody.jsonl"
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def arousal_scale(items: list[dict]):
    """Fit a scorer for how forcefully a clip is delivered, from a speaker's real clips.

    The score is a z-score within the speaker: the average of two standardised
    cues, pitch (log median F0) and spectral tilt (share of energy above
    2 kHz, which rises with vocal effort). Loudness is useless here because
    game audio is level-normalised. On Rat King this ranks ult shouts at the
    top and quiet threats at the bottom.

    Some lines have no pitch to measure: growls and rasps, which are often a
    speaker's most forceful lines (7-8% of Drifter's and Deadman Danny's
    clips, with the brightest tilt of all). Those are scored on tilt alone.

    Returns a function from a measured item to its score; it can be applied
    to synthesised audio to compare it on the same scale.
    """
    measured = [i for i in items if i.get("f0_median")]
    pitch = [math.log(i["f0_median"]) for i in measured]
    tilt = [i["tilt_db"] for i in measured]
    pitch_mean, pitch_sd = statistics.mean(pitch), statistics.pstdev(pitch)
    tilt_mean, tilt_sd = statistics.mean(tilt), statistics.pstdev(tilt)

    def score(item: dict) -> float | None:
        if item.get("tilt_db") is None:
            return None
        effort = (item["tilt_db"] - tilt_mean) / tilt_sd
        if not item.get("f0_median"):
            return effort
        return ((math.log(item["f0_median"]) - pitch_mean) / pitch_sd + effort) / 2

    return score


def word_gaps(item: dict) -> list[tuple[str, float]]:
    """[(text between two words, seconds of silence between them)] for an aligned item."""
    text = item["norm_text"]
    spans = word_spans(text)
    words = item["words"]
    if len(spans) != len(words):
        return []
    return [
        (text[spans[k - 1][1] : spans[k][0]], words[k]["start"] - words[k - 1]["end"])
        for k in range(1, len(spans))
    ]


def delivery(item: dict, arousal: float | None) -> str | None:
    """How a clip is delivered, as marks for dataset.punctuate: one per word.

    None when the alignment and the text disagree; the line is then left as
    written.
    """
    text = item["norm_text"]
    spans = word_spans(text)
    words = item["words"]
    if len(spans) != len(words) or not spans:
        return None

    marks = []
    for k in range(1, len(spans)):
        between = text[spans[k - 1][1] : spans[k][0]]
        gap = words[k]["start"] - words[k - 1]["end"]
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


def relabel(item: dict, arousal: float | None) -> str:
    """The clip's normalised text with punctuation rewritten to match its delivery."""
    return punctuate(item["norm_text"], delivery(item, arousal))


def build_labels(hero: str) -> dict[str, dict]:
    """Write data/dataset/<hero>/labels.json: {clip id: {text, arousal}}."""
    items = load_measurements(hero)
    score = arousal_scale(items)
    labels = {i["id"]: {"text": relabel(i, score(i)), "arousal": score(i)} for i in items}
    (dataset_dir(hero) / "labels.json").write_text(
        json.dumps(labels, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return labels


_MARK_FOR = {" ": " ", ", ": ",", ". ": "."}


def marks_between(plain: str, labelled: str) -> str | None:
    """The marks with which dataset.punctuate turns `plain` into `labelled`.

    None when the two differ by more than punctuate can write.
    """
    spans, new = word_spans(plain), word_spans(labelled)
    if not spans or len(spans) != len(new):
        return None
    marks = []
    for k in range(1, len(spans)):
        written = plain[spans[k - 1][1] : spans[k][0]]
        wanted = labelled[new[k - 1][1] : new[k][0]]
        marks.append("=" if wanted == written else _MARK_FOR.get(wanted, "#"))
    ending = labelled[new[-1][1] :]
    kept = plain[spans[-1][1] :].strip() or "."
    marks.append("=" if ending == kept else ending if ending in ("!", ".") else "#")
    return "".join(marks) if punctuate(plain, "".join(marks)) == labelled else None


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
    out, k = [], 0
    for a, b in word_spans(written):
        want, have = _letters(written[a:b]), ""
        while len(have) < len(want) and k < len(spoken):
            have += _letters(spoken[k])
            k += 1
        if have != want:
            return None
        out.append(marks[k - 1])
    return "".join(out) if out and k == len(spoken) else None


def _letters(word: str) -> str:
    return word.replace("'", "").lower()


def build_delivery(hero: str) -> dict[str, dict]:
    """{clip id: {marks, arousal}}: the hero's labels without their words.

    This is what a voice is published with (see weights.py). Someone who has
    the game's subtitles gets the labels back with dataset.punctuate; nobody
    else gets any text. It is read off labels.json, the labels the model was
    trained on, and not measured again: those are what the hero's settings
    were tuned against, and the thresholds have moved since the first heroes.
    """
    labels = json.loads((dataset_dir(hero) / "labels.json").read_text(encoding="utf-8"))
    normalised = {i["id"]: i["norm_text"] for i in load_measurements(hero)}
    built = {}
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


def rate(item: dict) -> float | None:
    """Letters per second from the first word to the last, pauses included; None under three words."""
    words = item["words"]
    if len(words) < 3 or words[-1]["end"] <= words[0]["start"]:
        return None
    return sum(len(w["w"]) for w in words) / (words[-1]["end"] - words[0]["start"])


def slower_lines(hero: str, share: float) -> set[str]:
    """Ids of the lines no faster than `share` of the hero's lines are, and of those too short to rate.

    What the prosody half of a fast talker is trained on when heroes.py gives
    them `train_slowest`: their unhurried delivery.
    """
    paces = {i["id"]: rate(i) for i in load_measurements(hero)}
    rated = sorted(pace for pace in paces.values() if pace is not None)
    limit = rated[min(len(rated) - 1, int(len(rated) * share))]
    return {clip_id for clip_id, pace in paces.items() if pace is None or pace <= limit}


def fastest_stretch(item: dict) -> float:
    """Letters per second over the fastest three consecutive words of an aligned item."""
    words = item["words"]
    best = 0.0
    for k in range(len(words) - 2):
        window = words[k : k + 3]
        seconds = max(window[-1]["end"] - window[0]["start"], 0.01)
        best = max(best, sum(len(w["w"]) for w in window) / seconds)
    return best


def _quantile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


# What the cast does on average: for a hero with so few lines that a kind of
# gap never occurs in them (Savannah never says two sentences in one clip).
_TYPICAL_GAPS = {"unmarked": 0.05, "comma": 0.07, "stop": 0.6}


def profile(hero: str) -> dict:
    """How the hero really speaks, from the measured clips: the yardstick for synthesis.

        gap_unmarked, gap_comma, gap_stop   median silence between words, by what is written there
        arousal_calm, arousal_exclaimed     median arousal of lines relabelled "." and "!"
        arousal_exclaimed_p90, arousal_max  how forceful the forceful lines get
        rate                                median letters per second, pauses included
        glitch_rate                         a three-word stretch faster than this is not speech
                                            the hero produces: 98.5% of real clips stay under it
    """
    items = load_measurements(hero)
    score = arousal_scale(items)
    labels = json.loads((dataset_dir(hero) / "labels.json").read_text(encoding="utf-8"))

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
        "gap_unmarked": statistics.median(gaps["unmarked"] or [_TYPICAL_GAPS["unmarked"]]),
        "gap_comma": statistics.median(gaps["comma"] or [_TYPICAL_GAPS["comma"]]),
        "gap_stop": statistics.median(gaps["stop"] or [_TYPICAL_GAPS["stop"]]),
        "arousal_calm": statistics.median(by_mark["."]),
        "arousal_exclaimed": statistics.median(by_mark["!"]),
        "arousal_exclaimed_p90": _quantile(by_mark["!"], 0.9),
        "arousal_max": _quantile([a for a in map(score, items) if a is not None], 0.995),
        "rate": statistics.median(rates),
        "glitch_rate": _quantile([fastest_stretch(i) for i in items if len(i["words"]) >= 3], 0.985),
    }

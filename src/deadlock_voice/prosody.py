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
import re
import statistics

from .dataset import dataset_dir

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

_WORD = re.compile(r"[A-Za-z']+")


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
    spans = [m.span() for m in _WORD.finditer(text) if m.group().strip("'")]
    words = item["words"]
    if len(spans) != len(words):
        return []
    return [
        (text[spans[k - 1][1] : spans[k][0]], words[k]["start"] - words[k - 1]["end"])
        for k in range(1, len(spans))
    ]


def relabel(item: dict, arousal: float | None) -> str:
    """The clip's normalised text with punctuation rewritten to match its delivery."""
    text = item["norm_text"]
    spans = [m.span() for m in _WORD.finditer(text) if m.group().strip("'")]
    words = item["words"]
    if len(spans) != len(words) or not spans:
        return text  # alignment and text disagree: leave the line as written

    out = [text[: spans[0][1]]]
    for k in range(1, len(spans)):
        between = text[spans[k - 1][1] : spans[k][0]]
        gap = words[k]["start"] - words[k - 1]["end"]
        if not any(mark in between for mark in ".!?"):
            if gap >= LONG_PAUSE:
                between = ". "
            elif "," in between:
                if gap < SPOKEN_THROUGH:
                    between = " "
            elif gap >= SHORT_PAUSE:
                between = ", "
        out.append(between + text[spans[k][0] : spans[k][1]])

    ending = text[spans[-1][1] :].strip()
    if "?" not in ending and arousal is not None:
        if arousal >= FORCEFUL:
            ending = "!"
        elif arousal <= CALM:
            ending = "."
    return "".join(out) + (ending or ".")


def build_labels(hero: str) -> dict[str, dict]:
    """Write data/dataset/<hero>/labels.json: {clip id: {text, arousal}}."""
    items = load_measurements(hero)
    score = arousal_scale(items)
    labels = {i["id"]: {"text": relabel(i, score(i)), "arousal": score(i)} for i in items}
    (dataset_dir(hero) / "labels.json").write_text(
        json.dumps(labels, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return labels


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

    rates = [
        sum(len(w["w"]) for w in i["words"]) / (i["words"][-1]["end"] - i["words"][0]["start"])
        for i in items
        if len(i["words"]) >= 3 and i["words"][-1]["end"] > i["words"][0]["start"]
    ]
    return {
        "clips": len(items),
        "unaligned": sum(not word_gaps(i) and len(i["words"]) != 1 for i in items),
        "gap_unmarked": statistics.median(gaps["unmarked"]),
        "gap_comma": statistics.median(gaps["comma"]),
        "gap_stop": statistics.median(gaps["stop"]),
        "arousal_calm": statistics.median(by_mark["."]),
        "arousal_exclaimed": statistics.median(by_mark["!"]),
        "arousal_exclaimed_p90": _quantile(by_mark["!"], 0.9),
        "arousal_max": _quantile([a for a in map(score, items) if a is not None], 0.995),
        "rate": statistics.median(rates),
        "glitch_rate": _quantile([fastest_stretch(i) for i in items if len(i["words"]) >= 3], 0.985),
    }

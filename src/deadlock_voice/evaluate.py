"""Check, by measurement, that the model does what punctuation asks.

    uv run dlv-eval --hero viper --name check [--gpt X.ckpt --sovits Y.pth] [--fixed-reference]
    uv run dlv-eval --hero viper --audition [--also clip_id,clip_id]

The first form synthesises the test lines of config/evaluation.yaml several times (generation
is random, and one take says little), force-aligns the result, and reports,
next to the same figures for the hero's real recordings: glitches (takes where
words are crammed together faster than the hero ever speaks, the usual way
this model fails), the silence at commas and full stops with the
`sentence_pause` that would match the hero's own, the pace, and how forceful
"!" and "!!" lines come out on the arousal scale fitted to the hero's real
clips. It ends with two scores for the voice itself (scripts/gsv_eval.py): how
close the synthesised speaker is to the hero's held-out real clips, and how
many words a speech recogniser gets wrong.

The second form helps choose a hero's three reference clips (heroes.yaml). For
each intensity level it synthesises a few lines with each likely clip and
ranks the clips by how close the result lands to the hero's real delivery at
that level, and by whether it still sounds like the hero.

None of this says how good the voice sounds. Samples land in
data/samples/<hero>/<name>/ for listening.
"""

from __future__ import annotations

import argparse
import contextlib
import math
import shutil
import statistics
from collections.abc import Iterator
from pathlib import Path
from typing import Any, TypedDict

from . import config
from .dataset import Clip, dataset_dir, is_holdout, load_manifest, speakable
from .files import read_jsonl, write_json, write_jsonl
from .gsv import GsvServer, run_script
from .heroes import DEFAULT_TEMPERATURE, DEFAULT_TOP_K, sampling, speed
from .paths import DATA_DIR, MODELS_DIR, SCRIPTS_DIR
from .prosody import arousal_scale, fastest_stretch, load_measurements, profile, rate, word_gaps
from .voice import LEVEL_KEYS, HeroVoice, intensity, split_sentences

SETTINGS: dict[str, Any] = config.load("evaluation")
LINES: tuple[str, ...] = tuple(SETTINGS["lines"])

PORT: int = SETTINGS["port"]
SEEDS: tuple[int, ...] = tuple(SETTINGS["seeds"])

EMBEDDING_SECONDS: float = SETTINGS["speaker"]["embedding_seconds"]
FEWEST_REAL_CLIPS: int = SETTINGS["speaker"]["fewest_real_clips"]
MOST_REAL_CLIPS: int = SETTINGS["speaker"]["most_real_clips"]

MISSED_STOP_SECONDS: float = SETTINGS["missed_pause"]["stop_seconds"]
MISSED_COMMA_SECONDS: float = SETTINGS["missed_pause"]["comma_seconds"]

LEAST_SENTENCE_PAUSE_SECONDS: float = SETTINGS["sentence_pause"]["least_seconds"]
MOST_SENTENCE_PAUSE_SECONDS: float = SETTINGS["sentence_pause"]["most_seconds"]
KEPT_BY_SENTENCES_SECONDS: float = SETTINGS["sentence_pause"]["kept_by_sentences_seconds"]

AUDITION: dict[str, Any] = SETTINGS["audition"]
AUDITION_SEEDS: tuple[int, ...] = tuple(AUDITION["seeds"])
# By intensity level: ordinary, "!", and "!!" or ALL CAPS.
AUDITION_LINES: tuple[tuple[str, ...], ...] = tuple(
    tuple(AUDITION["lines"][level]) for level in ("default", "forceful", "shouted"))
REFERENCE_ABOVE_DEFAULT: float = AUDITION["reference_above"]["default"]
REFERENCE_ABOVE_FORCEFUL: float = AUDITION["reference_above"]["forceful"]
WANTED_ABOVE_FORCEFUL: float = AUDITION["wanted_above_forceful"]
FEWEST_WORDS: int = AUDITION["fewest_words"]
SELECT_WITHIN: float = AUDITION["select_within"]
CALM_AT_MOST: float = AUDITION["calm_at_most"]
JOINED_SHORTEST_SECONDS: float = AUDITION["joined"]["shortest_seconds"]
JOINED_LONGEST_SECONDS: float = AUDITION["joined"]["longest_seconds"]
JOINED_GROUP_SECONDS: float = AUDITION["joined"]["group_seconds"]
JOINED_FEWEST_WORDS: int = AUDITION["joined"]["fewest_words"]
GLITCHED_WEIGHT: float = AUDITION["score"]["glitched"]
MISSED_COMMAS_WEIGHT: float = AUDITION["score"]["missed_commas"]
SIMILARITY_WEIGHT: float = AUDITION["score"]["similarity"]
FAR_SIMILARITY_WEIGHT: float = AUDITION["score"]["far_similarity"]
FAR_SIMILARITY_MARGIN: float = AUDITION["score"]["far_similarity_margin"]
UNMEASURED_SCORE: float = AUDITION["score"]["unmeasured"]

# A take as scripts/gsv_prosody.py measured it.
Take = dict[str, Any]

# What one run of `evaluate` measured, as saved in metrics.json; `real` is the
# hero's own profile (prosody.profile). Two keys are not identifiers, hence this form.
Metrics = TypedDict("Metrics", {
    "name": str,
    "takes": int,
    "glitched": int,
    "glitched_ids": list[str],
    "gap_unmarked": float,
    "gap_comma": float,
    "gap_stop": float,
    "rate": float,
    "rate_exclaimed": float,
    "stops_under_0.2s": str,
    "commas_under_0.1s": str,
    "arousal_calm": float,
    "arousal_exclaimed": float,
    "pairs_louder": str,
    "arousal_shouted": float | None,
    "sentence_pause": float,
    "comma_sentences": int,
    "requests_per_comma_sentence": float,
    "sentence_pause_to_match": float,
    "real": dict[str, float],
})


class AuditionRow(TypedDict):
    """How one candidate reference clip did at one intensity level; a lower `score` is better."""

    clip: str
    reference_arousal: float
    text: str
    seconds: float
    glitched: int
    takes: int
    arousal: float | None
    arousal_spread: float | None
    gap_comma: float | None
    commas_missed: int
    rate: float | None
    similarity: float
    score: float


def typed_lines() -> list[str]:
    """Give the test lines as a player would type them."""
    return list(LINES)


@contextlib.contextmanager
def engine_server(hero: str, gpt: Path, sovits: Path) -> Iterator[GsvServer]:
    """Run an engine server for the evaluation alone, so that a running chat window is left alone."""
    server = GsvServer(port=PORT)
    server.start(hero, str(gpt), str(sovits))
    try:
        yield server
    finally:
        server.stop()


def is_glitched(item: Take, glitch_rate: float) -> bool:
    """Tell whether nothing was aligned, or three words in a row run faster than `glitch_rate`.

    `glitch_rate` is letters per second, from prosody.profile: speech faster
    than the hero ever produces is skipped or smeared words.
    """
    return not item["words"] or fastest_stretch(item) > glitch_rate


def measure(out: Path, takes: list[Take]) -> list[Take]:
    """Force-align and measure synthesised takes ({id, wav, text, ...}), and return them measured."""
    write_jsonl(out / "prosody_in.jsonl", takes)
    run_script(str(SCRIPTS_DIR / "gsv_prosody.py"), str(out / "prosody_in.jsonl"), str(out / "prosody.jsonl"))
    return read_jsonl(out / "prosody.jsonl")


def holdout_dir(hero: str) -> Path:
    """Fill and return data/samples/<hero>/holdout-real/, the real clips the model never trained on.

    The speaker comparison ignores clips shorter than `EMBEDDING_SECONDS`, and
    a hero recorded mostly in pings (Sinclair) may have next to no held-out
    clip that long. Then the longest of the hero's other clips are added, up
    to `MOST_REAL_CLIPS` in all. Those were trained on, which does not matter
    for saying whose voice it is.
    """
    out = DATA_DIR / "samples" / hero / "holdout-real"
    clips = load_manifest(hero)
    if not out.is_dir():
        out.mkdir(parents=True)
        for clip in clips:
            if is_holdout(clip["id"]):
                shutil.copy2(clip["wav"], out / clip["wav"].name)
    long_enough = [c for c in clips if c["duration_s"] >= EMBEDDING_SECONDS and not c.get("sound")]
    held = sum(is_holdout(c["id"]) for c in long_enough)
    if held < FEWEST_REAL_CLIPS:
        others = sorted((c for c in long_enough if not is_holdout(c["id"])), key=lambda c: -c["duration_s"])
        for clip in others[:MOST_REAL_CLIPS - held]:
            if not (out / clip["wav"].name).is_file():
                shutil.copy2(clip["wav"], out / clip["wav"].name)
    return out


def voice_check(hero: str, out: Path, typed: list[str]) -> None:
    """Print speaker similarity and word error rate for one take of each line in `out`."""
    takes = out / "voice"
    shutil.rmtree(takes, ignore_errors=True)
    takes.mkdir()
    for n in range(1, len(typed) + 1):
        shutil.copy2(out / f"{n:02d}-s{SEEDS[0]}.wav", takes / f"{n:02d}.wav")
    # Another hero's clips give the score of a different speaker, for comparison.
    other = "ratking" if hero != "ratking" else next(
        (h.name for h in sorted((DATA_DIR / "dataset").iterdir())
         if h.name != hero and (h / "manifest.jsonl").is_file()), None)
    # The engine-side script reads the lines from a file.
    lines_file = out / "lines.txt"
    lines_file.write_text("".join(line + "\n" for line in typed), encoding="utf-8")
    arguments = ["--real", str(holdout_dir(hero)), "--lines", str(lines_file)]
    if other:
        arguments += ["--other", str(holdout_dir(other))]
    run_script(str(SCRIPTS_DIR / "gsv_eval.py"), *arguments, str(takes))


def speaker_similarity(hero: str, out: Path) -> tuple[dict[str, float], float]:
    """Score how much each take listed in out/prosody_in.jsonl sounds like the hero.

    Returns
    -------
    tuple[dict[str, float], float]
        The score of each take by its id, and the score the hero's real clips
        get against each other, which is the most a take could reach.
    """
    run_script(str(SCRIPTS_DIR / "gsv_similarity.py"), "--real", str(holdout_dir(hero)),
         str(out / "prosody_in.jsonl"), str(out / "similarity.jsonl"))
    scores = {row["id"]: row["similarity"] for row in read_jsonl(out / "similarity.jsonl")}
    return scores, scores.pop("__real__")


def gap_kind(between: str) -> str:
    """Name what is written between two words: a "stop", a "comma" or "unmarked"."""
    return "stop" if any(m in between for m in ".!?") else "comma" if "," in between else "unmarked"


def evaluate(hero: str, name: str, gpt: Path, sovits: Path, mood_references: bool,
             temperature: float | None = None, top_k: int | None = None) -> Metrics:
    """Synthesise the test lines as the chat window would and measure them.

    Parameters
    ----------
    name : str
        The label of this run, and the folder under data/samples/<hero>/ that
        its samples and metrics.json go to.
    mood_references : bool
        False imitates the calm default clip for every line, to isolate what
        the model does with punctuation alone.
    temperature, top_k
        How freely the model samples; the hero's own when left out.
    """
    own = sampling(hero)
    temperature = own["temperature"] if temperature is None else temperature
    top_k = own["top_k"] if top_k is None else top_k
    typed = typed_lines()
    texts = [speakable(t) for t in typed]
    out = DATA_DIR / "samples" / hero / name
    out.mkdir(parents=True, exist_ok=True)

    with engine_server(hero, gpt, sovits) as server:
        requests_with_comma = 0

        def synthesise(text: str, wav: Path, ref_text: str, seed: int, takes: int, longest: float) -> list[bytes]:
            nonlocal requests_with_comma
            requests_with_comma += "," in text
            return server.takes(text, wav, ref_text, seed, takes, longest, temperature, top_k, speed(hero))

        voice = HeroVoice(hero, synthesise, mood_references)
        for n, text in enumerate(typed, 1):
            for seed in SEEDS:
                audio, _ = voice.synthesise(text, seed)
                (out / f"{n:02d}-s{seed}.wav").write_bytes(audio)

    items = measure(out, [
        {"id": f"{n:02d}-s{seed}", "line": n, "seed": seed,
         "wav": str(out / f"{n:02d}-s{seed}.wav"), "text": text}
        for n, text in enumerate(texts, 1) for seed in SEEDS
    ])

    real = profile(hero)
    glitched = [i for i in items if is_glitched(i, real["glitch_rate"])]
    clean = [i for i in items if not is_glitched(i, real["glitch_rate"])]

    # Pauses are judged on clean takes only: a glitch has no meaningful timing.
    gaps: dict[str, list[float]] = {"unmarked": [], "comma": [], "stop": []}
    for item in clean:
        for between, gap in word_gaps(item):
            gaps[gap_kind(between)].append(gap)

    score = arousal_scale(load_measurements(hero))
    by_take = {(i["line"], i["seed"]): score(i) for i in items}
    # The same words ending in "." and then in "!", on neighbouring lines.
    pairs = []
    for n in range(1, len(texts)):
        if texts[n - 1].endswith(".") and texts[n] == texts[n - 1][:-1] + "!":
            for seed in SEEDS:
                calm, exclaimed = by_take.get((n, seed)), by_take.get((n + 1, seed))
                if calm is not None and exclaimed is not None:
                    pairs.append((calm, exclaimed))

    shouted = [
        by_take[(n, seed)]
        for n, text in enumerate(typed, 1) if intensity(text) == 2
        for seed in SEEDS if by_take.get((n, seed)) is not None
    ]

    # Pace is judged on one-sentence lines, which is what the recordings mostly
    # are; plain and exclaimed ones apart, because each imitates its own clip.
    rates: dict[bool, list[float]] = {False: [], True: []}
    for item in clean:
        if len(split_sentences(item["text"])) == 1 and (pace := rate(item)) is not None:
            rates[intensity(typed[item["line"] - 1]) > 0].append(pace)

    gap_stop = statistics.median(gaps["stop"])
    comma_sentences = sum("," in s for t in texts for s in split_sentences(t)) * len(SEEDS)
    result: Metrics = {
        "name": name,
        "takes": len(items),
        "glitched": len(glitched),
        "glitched_ids": [i["id"] for i in glitched],
        "gap_unmarked": statistics.median(gaps["unmarked"]),
        "gap_comma": statistics.median(gaps["comma"]),
        "gap_stop": gap_stop,
        "rate": statistics.median(rates[False]),
        "rate_exclaimed": statistics.median(rates[True]),
        "stops_under_0.2s": f"{sum(g < MISSED_STOP_SECONDS for g in gaps['stop'])}/{len(gaps['stop'])}",
        "commas_under_0.1s": f"{sum(g < MISSED_COMMA_SECONDS for g in gaps['comma'])}/{len(gaps['comma'])}",
        "arousal_calm": statistics.mean(a for a, _ in pairs),
        "arousal_exclaimed": statistics.mean(b for _, b in pairs),
        "pairs_louder": f"{sum(b > a for a, b in pairs)}/{len(pairs)}",
        "arousal_shouted": statistics.mean(shouted) if shouted else None,
        "sentence_pause": voice.sentence_pause,
        # Sentences with a comma, and how many requests each took on average:
        # 1.0 unless a sentence had to be made again because no take of it was
        # of a plausible length. (Each request makes 1 + comma_retries takes.)
        "comma_sentences": comma_sentences,
        "requests_per_comma_sentence": requests_with_comma / max(1, comma_sentences),
        # The inserted silence that would land the full-stop gap on the hero's own.
        "sentence_pause_to_match": round(min(MOST_SENTENCE_PAUSE_SECONDS, max(
            LEAST_SENTENCE_PAUSE_SECONDS, voice.sentence_pause + real["gap_stop"] - gap_stop)), 2),
        "real": real,
    }
    write_json(out / "metrics.json", result)
    return result


def report(result: Metrics) -> None:
    """Print what `evaluate` measured, beside the same figures for the hero's real recordings."""
    real = result["real"]
    print(f"\n{result['name']}        (in brackets: the hero's real recordings)")
    print(f"  glitched takes: {result['glitched']}/{result['takes']}")
    print(f"  silence (median): unmarked {result['gap_unmarked']:.2f}s ({real['gap_unmarked']:.2f}), "
          f"comma {result['gap_comma']:.2f}s ({real['gap_comma']:.2f}), "
          f"full stop {result['gap_stop']:.2f}s ({real['gap_stop']:.2f})")
    print(f"  missed pauses: {result['stops_under_0.2s']} full stops under 0.2s, "
          f"{result['commas_under_0.1s']} commas under 0.1s")
    print(f"  pace on one-sentence lines: {result['rate']:.1f} letters a second plain, "
          f"{result['rate_exclaimed']:.1f} exclaimed ({real['rate']:.1f})")
    shouted = result["arousal_shouted"]
    print(f"  arousal: '.' {result['arousal_calm']:+.2f} ({real['arousal_calm']:+.2f}), "
          f"'!' {result['arousal_exclaimed']:+.2f} ({real['arousal_exclaimed']:+.2f}), "
          f"'!!'/CAPS {'n/a' if shouted is None else format(shouted, '+.2f')} "
          f"(top {real['arousal_max']:+.2f}); "
          f"'!' more forceful than '.' in {result['pairs_louder']} pairs")
    print(f"  sentence_pause {result['sentence_pause']:.2f}s; "
          f"{result['sentence_pause_to_match']:.2f}s would match the real full stop")
    if result["requests_per_comma_sentence"] > 1.0:
        print(f"  made again for want of a plausible take: {result['requests_per_comma_sentence']:.2f} requests "
              f"per sentence with a comma ({result['comma_sentences']} such sentences)")


def is_usable(clip: Clip, measured: dict[str, Take], glitch_rate: float, min_words: int) -> bool:
    """Tell whether a clip is fit to be imitated: a cleanly aligned statement with a measured arousal."""
    item = measured.get(clip["id"])
    return not (
        item is None or clip["arousal"] is None or "?" in clip["tts_text"] or clip.get("sound")
        or len(item["words"]) < min_words or not word_gaps(item) or is_glitched(item, glitch_rate)
    )


def candidates(voice: HeroVoice, measured: dict[str, Take], glitch_rate: float,
               target: float | None, count: int) -> list[Clip]:
    """Pick the reference clips worth trying for one level.

    They are the clean statements nearest `target` arousal or, for the shout,
    where `target` is None, simply the most forceful clips there are.
    """
    usable = [c for c in voice.candidates if is_usable(c, measured, glitch_rate, FEWEST_WORDS)]
    if target is None:
        return sorted(usable, key=lambda c: -c["arousal"])[:count]
    return sorted(usable, key=lambda c: abs(c["arousal"] - target))[:count]


def joined_shouts(voice: HeroVoice, measured: dict[str, Take], glitch_rate: float, count: int) -> list[Clip]:
    """Build joined references from the hero's most forceful short clips, strongest first.

    Clips too short to be a reference on their own are taken in order of
    arousal and grouped until each group is long enough. Lines that open with
    the same two words ("They took out Mina!", "They took out Silver!") are
    used once, so no reference is one sentence pattern repeated.
    """
    if count <= 0:
        return []
    short = sorted(
        (c for c in voice.clips.values()
         if JOINED_SHORTEST_SECONDS <= c["duration_s"] < JOINED_LONGEST_SECONDS
         and c["category"] != "ping_2d" and voice.is_dry(c)
         and is_usable(c, measured, glitch_rate, JOINED_FEWEST_WORDS)),
        key=lambda c: -c["arousal"],
    )
    groups: list[Clip] = []
    group: list[Clip] = []
    openings: set[str] = set()
    for clip in short:
        opening = " ".join(clip["tts_text"].lower().split()[:2])
        if opening in openings:
            continue
        openings.add(opening)
        group.append(clip)
        if sum(c["duration_s"] for c in group) >= JOINED_GROUP_SECONDS:
            groups.append(voice.reference([c["id"] for c in group]))
            group = []
            if len(groups) == count:
                break
    return groups


def clip_ids(reference: str) -> str | list[str]:
    """Split the id of a joined reference, written `a+b`, into the ids of its clips."""
    return reference.split("+") if "+" in reference else reference


def audition(hero: str, gpt: Path, sovits: Path, also: list[str], count: int = 8,
             apply: bool = False, levels: tuple[int, ...] = (0, 1, 2)) -> dict[str, list[AuditionRow]]:
    """Try candidate reference clips at each intensity level, and print them ranked.

    Parameters
    ----------
    also : list[str]
        Further clip ids to try; `a+b` asks for clips a and b joined into one
        reference.
    count : int
        How many candidates to find for each level.
    apply : bool
        Record the top clean candidate of each level in
        data/dataset/<hero>/references.json, which HeroVoice uses for whatever
        heroes.yaml leaves unset: a working voice straight after training,
        before anyone has chosen clips by hand. Only done when all three
        levels were tried.
    levels : tuple[int, ...]
        Which levels to try: 0 ordinary, 1 "!", 2 "!!".

    Returns
    -------
    dict[str, list[AuditionRow]]
        The candidates of each level, best first, keyed by the level's
        reference field (`default_reference` and so on).
    """
    out = DATA_DIR / "samples" / hero / "audition"
    out.mkdir(parents=True, exist_ok=True)
    real = profile(hero)
    measured = {i["id"]: i for i in load_measurements(hero)}
    # Output lands below its reference, so aim the references high. None is the
    # shout: simply as much as the voice has.
    targets = (real["arousal_calm"] + REFERENCE_ABOVE_DEFAULT,
               real["arousal_exclaimed"] + REFERENCE_ABOVE_FORCEFUL, None)
    # What the output should measure.
    wanted = (real["arousal_calm"], real["arousal_exclaimed"] + WANTED_ABOVE_FORCEFUL, None)

    takes: list[Take] = []
    with engine_server(hero, gpt, sovits) as server:
        voice = HeroVoice(hero, lambda text, wav, ref_text, seed, takes, longest: server.takes(
            text, wav, ref_text, seed, takes, longest, speed=speed(hero), **sampling(hero)))
        configured = [c["id"] for c in voice.level_references]
        tried: dict[str, Clip] = {}
        extra = [voice.reference(clip_ids(i)) for i in also]
        for level in levels:
            clips = candidates(voice, measured, real["glitch_rate"], targets[level], count)
            if level > 0:
                clips += joined_shouts(voice, measured, real["glitch_rate"], count // 2)
            else:
                # Hero-select lines are the hero introducing themselves: the
                # most in-character delivery there is. Try the calm ones.
                clips += [c for c in voice.candidates
                          if "_select_" in c["id"] and "?" not in c["tts_text"]
                          and c["arousal"] is not None and abs(c["arousal"] - targets[0]) <= SELECT_WITHIN]
            # Requested extras are tried where they could belong: calm clips
            # as the default, forceful ones at the two raised levels.
            clips += [voice.level_references[level],
                      *(c for c in extra if c and ((c["arousal"] or 0.0) <= CALM_AT_MOST) == (level == 0))]
            original = voice.level_references[level]
            for clip in {c["id"]: c for c in clips}.values():
                tried[clip["id"]] = clip
                voice.level_references[level] = clip
                for line in AUDITION_LINES[level]:
                    for seed in AUDITION_SEEDS:
                        take = f"L{level}-{len(takes):04d}"
                        audio, _ = voice.synthesise(line, seed)
                        (out / f"{take}.wav").write_bytes(audio)
                        takes.append({"id": take, "level": level, "clip": clip["id"],
                                      "wav": str(out / f"{take}.wav"), "text": speakable(line)})
            voice.level_references[level] = original

    score = arousal_scale(load_measurements(hero))
    results: dict[str, list[AuditionRow]] = {}
    by_clip: dict[tuple[int, str], list[Take]] = {}
    for item in measure(out, takes):
        by_clip.setdefault((item["level"], item["clip"]), []).append(item)
    similarity, ceiling = speaker_similarity(hero, out)
    for (level, clip_id), items in by_clip.items():
        clean = [i for i in items if not is_glitched(i, real["glitch_rate"])]
        arousals = [a for a in map(score, clean) if a is not None]
        commas = [gap for i in clean for between, gap in word_gaps(i) if gap_kind(between) == "comma"]
        rates = [r for r in map(rate, clean) if r is not None]
        glitched = len(items) - len(clean)
        arousal = statistics.mean(arousals) if arousals else None
        commas_missed = sum(g < MISSED_COMMA_SECONDS for g in commas)
        pace = statistics.median(rates) if rates else None
        likeness = statistics.mean(similarity[i["id"]] for i in items)
        # Lower is better: distance from the wanted arousal (for a shout, the
        # shortfall from the hero's most forceful), glitches, missed commas,
        # speech much faster or slower than the hero's own, and sounding less
        # like the hero.
        if arousal is None or not pace:
            points = UNMEASURED_SCORE
        else:
            miss = (abs(arousal - wanted[level]) if wanted[level] is not None
                    else max(0.0, real["arousal_max"] - arousal))
            points = (
                miss
                + GLITCHED_WEIGHT * glitched / len(items)
                + MISSED_COMMAS_WEIGHT * commas_missed / max(1, len(commas))
                + abs(math.log(pace / real["rate"]))
                + SIMILARITY_WEIGHT * (ceiling - likeness)
                + FAR_SIMILARITY_WEIGHT * max(0.0, ceiling - FAR_SIMILARITY_MARGIN - likeness)
            )
        results.setdefault(LEVEL_KEYS[level], []).append({
            "clip": clip_id,
            "reference_arousal": tried[clip_id]["arousal"],
            "text": tried[clip_id]["tts_text"],
            "seconds": tried[clip_id]["duration_s"],
            "glitched": glitched,
            "takes": len(items),
            "arousal": arousal,
            "arousal_spread": statistics.pstdev(arousals) if arousals else None,
            "gap_comma": statistics.median(commas) if commas else None,
            "commas_missed": commas_missed,
            "rate": pace,
            "similarity": likeness,
            "score": points,
        })

    print(f"\n{hero}: real '.' {real['arousal_calm']:+.2f}, '!' {real['arousal_exclaimed']:+.2f} "
          f"(p90 {real['arousal_exclaimed_p90']:+.2f}), top {real['arousal_max']:+.2f}; "
          f"comma {real['gap_comma']:.2f}s; rate {real['rate']:.1f} letters/s")
    print(f"speaker similarity: real clips score {ceiling:.3f} against each other")
    for key, rows in results.items():
        rows.sort(key=lambda r: r["score"])
        print(f"\n{key}\n  score  out  (ref)   glitch  comma  rate   sim  secs  clip  |  text")
        for r in rows:
            mark = "*" if r["clip"] in configured else " "
            out_arousal = "  n/a" if r["arousal"] is None else f"{r['arousal']:+.2f}"
            comma = " n/a" if r["gap_comma"] is None else f"{r['gap_comma']:.2f}"
            out_rate = " n/a" if r["rate"] is None else f"{r['rate']:4.1f}"
            print(f" {mark}{r['score']:5.2f} {out_arousal} ({r['reference_arousal']:+.2f}) "
                  f"{r['glitched']:>2}/{r['takes']:<2}  {comma}  {out_rate}  {r['similarity']:.2f}  "
                  f"{r['seconds']:.1f}  {r['clip']}  |  {r['text'][:90]}")
    write_json(out / "audition.json", results)
    if apply and len(levels) == 3:
        chosen: dict[str, str | list[str] | float] = {}
        for key, rows in results.items():
            clean_rows = [r for r in rows if r["glitched"] == 0 and r["arousal"] is not None] or rows
            chosen[key] = clip_ids(clean_rows[0]["clip"])
        # dlv-eval prints the exact figure afterwards.
        chosen["sentence_pause"] = round(
            max(LEAST_SENTENCE_PAUSE_SECONDS, real["gap_stop"] - KEPT_BY_SENTENCES_SECONDS), 2)
        path = dataset_dir(hero) / "references.json"
        write_json(path, chosen)
        print(f"\n-> {path}: {chosen}")
    return results


def main() -> None:
    """Run `dlv-eval`: measure a hero's voice, or audition reference clips for it."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--hero", default="ratking")
    parser.add_argument("--name", help="label for this run; also the sample folder")
    parser.add_argument("--gpt", type=Path)
    parser.add_argument("--sovits", type=Path)
    parser.add_argument("--fixed-reference", action="store_true",
                        help="use the calm default clip for every line, to isolate what the "
                             "model does with punctuation alone")
    parser.add_argument("--temperature", type=float,
                        help="how freely the model samples (default: the hero's own, "
                             f"{DEFAULT_TEMPERATURE} unless set)")
    parser.add_argument("--top-k", type=int, help=f"default: the hero's own, {DEFAULT_TOP_K} unless set")
    parser.add_argument("--audition", action="store_true",
                        help="try candidate reference clips for each intensity level")
    parser.add_argument("--also", default="",
                        help="with --audition: extra clip ids to try (calm ones as the default, "
                             "forceful ones for '!' and '!!'), comma-separated; a+b tries clips a "
                             "and b joined into one reference")
    parser.add_argument("--apply", action="store_true",
                        help="with --audition: save the top candidates as the hero's references "
                             "(used for anything heroes.yaml does not set)")
    parser.add_argument("--count", type=int, default=8,
                        help="with --audition: candidates per level (0: only the configured "
                             "clips and those given with --also)")
    parser.add_argument("--levels", default="0,1,2",
                        help="with --audition: which levels to try (0 ordinary, 1 '!', 2 '!!')")
    args = parser.parse_args()
    # Absolute: the synthesis script runs from the GPT-SoVITS checkout.
    gpt = (args.gpt or MODELS_DIR / args.hero / "gpt.ckpt").resolve()
    sovits = (args.sovits or MODELS_DIR / args.hero / "sovits.pth").resolve()
    for weights in (gpt, sovits):
        if not weights.is_file():
            # GPT-SoVITS would quietly fall back to the untrained base model.
            raise SystemExit(f"{weights} is missing - train {args.hero} first (dlv-train)")
    if args.audition:
        audition(args.hero, gpt, sovits, [i for i in args.also.split(",") if i], args.count,
                 apply=args.apply, levels=tuple(int(n) for n in args.levels.split(",")))
        return
    if not args.name:
        parser.error("--name is required (or use --audition)")
    report(evaluate(
        args.hero, args.name, gpt, sovits,
        mood_references=not args.fixed_reference,
        temperature=args.temperature, top_k=args.top_k,
    ))
    voice_check(args.hero, DATA_DIR / "samples" / args.hero / args.name, typed_lines())


if __name__ == "__main__":
    main()

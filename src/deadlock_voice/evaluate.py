"""Check, by measurement, that the model does what punctuation asks.

    uv run dlv-eval --hero viper --name check [--gpt X.ckpt --sovits Y.pth] [--fixed-reference]
    uv run dlv-eval --hero viper --audition [--also clip_id,clip_id]

The first form synthesises eval/prosody_lines.txt several times (generation
is random, and one take says little), force-aligns the result, and reports,
next to the same figures for the hero's real recordings:

  * glitches: takes where words are crammed together faster than the hero
    ever speaks, the usual way this model fails;
  * how long the silence is at commas, at full stops, and where nothing is
    written, and the `sentence_pause` that would match the hero's own;
  * how forceful "!" lines come out compared with the same words ending in
    ".", and how forceful "!!" / ALL CAPS lines are, on the arousal scale
    fitted to the hero's real clips.

The second form helps choose a hero's three reference clips (heroes.py). For
each intensity level it takes the clips whose measured delivery is nearest
the target, synthesises a few lines with each, and ranks them by how close
the result lands to the hero's real delivery at that level, and by whether it
still sounds like the hero (speaker similarity to held-out real clips).

The first form ends with two scores for the voice itself (scripts/gsv_eval.py):
how close the synthesised speaker is to the hero's held-out real clips, and
how many words a speech recogniser gets wrong.

None of this says how good the voice sounds. Samples land in
data/samples/<hero>/<name>/ for listening.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import statistics
from pathlib import Path

from .dataset import is_holdout, load_manifest, speakable
from .gsv import MODELS_DIR, GsvServer, _run
from .heroes import sampling, speed
from .paths import DATA_DIR, PROJECT_ROOT
from .prosody import arousal_scale, fastest_stretch, load_measurements, profile, rate, word_gaps
from .voice import _LEVEL_KEYS, HeroVoice, intensity, split_sentences

_LINES = PROJECT_ROOT / "eval" / "prosody_lines.txt"
# scripts/gsv_similarity.py and gsv_eval.py leave out real clips shorter than
# this; with fewer than _FEWEST_REAL_CLIPS left, _holdout_dir adds more.
_EMBEDDING_SECONDS = 1.5
_FEWEST_REAL_CLIPS = 5
_SCRIPTS = PROJECT_ROOT / "scripts"
SEEDS = (11, 22, 33, 44)

# What each candidate reference is asked to say, per intensity level.
_AUDITION_LINES = (
    ("I got the urn, you got the lane, we both get paid.", "They're pushing the base.",
     "Somebody help me.", "I'm going back to base, cover me.", "That was a terrible fight."),
    ("Get out of my lane!", "They're pushing the base!", "Nice shot!",
     "Somebody help me!", "Push mid now, they're all dead!"),
    ("Get out of my lane!!", "THEY ARE ALL DEAD", "Nice shot!!",
     "I HATE YOU!!", "Somebody help me!!"),
)
_AUDITION_SEEDS = (11, 22)


def is_glitched(item: dict, glitch_rate: float) -> bool:
    """True if nothing was aligned, or three words in a row run faster than `glitch_rate`.

    `glitch_rate` is letters per second, from prosody.profile: speech faster
    than the hero ever produces is skipped or smeared words.
    """
    return not item["words"] or fastest_stretch(item) > glitch_rate


def _measure(out: Path, takes: list[dict]) -> list[dict]:
    """Force-align and measure synthesised takes ({id, wav, text, ...}); returns them measured."""
    (out / "prosody_in.jsonl").write_text("\n".join(json.dumps(t) for t in takes) + "\n")
    _run(str(_SCRIPTS / "gsv_prosody.py"), str(out / "prosody_in.jsonl"), str(out / "prosody.jsonl"))
    return [json.loads(line) for line in (out / "prosody.jsonl").read_text(encoding="utf-8").splitlines()]


def _holdout_dir(hero: str) -> Path:
    """data/samples/<hero>/holdout-real/: the real clips the model never trained on.

    The speaker comparison ignores clips under 1.5 s. A hero recorded mostly
    in pings (Sinclair) may have next to no held-out clip that long. Then the
    longest of the hero's other clips are added, up to forty in all. Those
    were trained on, which does not matter for saying whose voice it is.
    """
    out = DATA_DIR / "samples" / hero / "holdout-real"
    clips = load_manifest(hero)
    if not out.is_dir():
        out.mkdir(parents=True)
        for clip in clips:
            if is_holdout(clip["id"]):
                shutil.copy2(clip["wav"], out / clip["wav"].name)
    long_enough = [c for c in clips if c["duration_s"] >= _EMBEDDING_SECONDS and not c.get("sound")]
    held = sum(is_holdout(c["id"]) for c in long_enough)
    if held < _FEWEST_REAL_CLIPS:
        others = sorted((c for c in long_enough if not is_holdout(c["id"])), key=lambda c: -c["duration_s"])
        for clip in others[:40 - held]:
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
    other = "ratking" if hero != "ratking" else next(
        (h.name for h in sorted((DATA_DIR / "dataset").iterdir())
         if h.name != hero and (h / "manifest.jsonl").is_file()), None)
    arguments = ["--real", str(_holdout_dir(hero)), "--lines", str(_LINES)]
    if other:
        arguments += ["--other", str(_holdout_dir(other))]
    _run(str(_SCRIPTS / "gsv_eval.py"), *arguments, str(takes))


def _similarity(hero: str, out: Path) -> tuple[dict[str, float], float]:
    """Speaker similarity of the takes listed in out/prosody_in.jsonl: ({take id: score}, ceiling)."""
    _run(str(_SCRIPTS / "gsv_similarity.py"), "--real", str(_holdout_dir(hero)),
         str(out / "prosody_in.jsonl"), str(out / "similarity.jsonl"))
    scores = {}
    for line in (out / "similarity.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        scores[row["id"]] = row["similarity"]
    return scores, scores.pop("__real__")


def _gap_kind(between: str) -> str:
    return "stop" if any(m in between for m in ".!?") else "comma" if "," in between else "unmarked"


def evaluate(hero: str, name: str, gpt: Path, sovits: Path, mood_references: bool,
             temperature: float | None = None, top_k: int | None = None) -> dict:
    """Synthesise the test lines as the chat window would and measure them.

    `temperature` and `top_k` default to the hero's own (heroes.py).
    """
    own = sampling(hero)
    temperature = own["temperature"] if temperature is None else temperature
    top_k = own["top_k"] if top_k is None else top_k
    typed = [t.strip() for t in _LINES.read_text(encoding="utf-8").splitlines() if t.strip()]
    texts = [speakable(t) for t in typed]
    out = DATA_DIR / "samples" / hero / name
    out.mkdir(parents=True, exist_ok=True)

    # Through the same code path the chat window uses, on a server of its own
    # so a running chat window is left alone.
    server = GsvServer(port=9881)
    server.start(hero, str(gpt), str(sovits))
    calls = {"all": 0, "with_comma": 0}

    def synthesise(text: str, wav: Path, ref_text: str, seed: int, takes: int, longest: float) -> list[bytes]:
        calls["all"] += 1
        calls["with_comma"] += "," in text
        return server.takes(text, wav, ref_text, seed, takes, longest, temperature, top_k, speed(hero))

    try:
        voice = HeroVoice(hero, synthesise, mood_references)
        for n, text in enumerate(typed, 1):
            for seed in SEEDS:
                audio, _ = voice.synthesise(text, seed)
                (out / f"{n:02d}-s{seed}.wav").write_bytes(audio)
    finally:
        server.stop()

    items = _measure(out, [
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
            gaps[_gap_kind(between)].append(gap)

    score = arousal_scale(load_measurements(hero))
    by_take = {(i["line"], i["seed"]): score(i) for i in items}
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
    result = {
        "name": name,
        "takes": len(items),
        "glitched": len(glitched),
        "glitched_ids": [i["id"] for i in glitched],
        "gap_unmarked": statistics.median(gaps["unmarked"]),
        "gap_comma": statistics.median(gaps["comma"]),
        "gap_stop": gap_stop,
        "rate": statistics.median(rates[False]),
        "rate_exclaimed": statistics.median(rates[True]),
        "stops_under_0.2s": f"{sum(g < 0.2 for g in gaps['stop'])}/{len(gaps['stop'])}",
        "commas_under_0.1s": f"{sum(g < 0.1 for g in gaps['comma'])}/{len(gaps['comma'])}",
        "arousal_calm": statistics.mean(a for a, _ in pairs),
        "arousal_exclaimed": statistics.mean(b for _, b in pairs),
        "pairs_louder": f"{sum(b > a for a, b in pairs)}/{len(pairs)}",
        "arousal_shouted": statistics.mean(shouted) if shouted else None,
        "sentence_pause": voice.sentence_pause,
        # Sentences with a comma, and how many requests each took on average:
        # 1.0 unless a sentence had to be made again because no take of it
        # was of a plausible length. (Each request makes 1 + comma_retries
        # takes at once.)
        "comma_sentences": (comma_sentences := sum(
            "," in s for t in texts for s in split_sentences(t)) * len(SEEDS)),
        "requests_per_comma_sentence": calls["with_comma"] / max(1, comma_sentences),
        # The inserted silence that would land the full-stop gap on the hero's own.
        "sentence_pause_to_match": round(
            min(0.7, max(0.05, voice.sentence_pause + real["gap_stop"] - gap_stop)), 2),
        "real": real,
    }
    (out / "metrics.json").write_text(json.dumps(result, indent=1))
    return result


def report(result: dict) -> None:
    real = result["real"]
    print(f"\n{result['name']}        (in brackets: the hero's real recordings)")
    print(f"  glitched takes: {result['glitched']}/{result['takes']}")
    print(f"  silence (median): unmarked {result['gap_unmarked']:.2f}s ({real['gap_unmarked']:.2f}), "
          f"comma {result['gap_comma']:.2f}s ({real['gap_comma']:.2f}), "
          f"full stop {result['gap_stop']:.2f}s ({real['gap_stop']:.2f})")
    print(f"  missed pauses: {result['stops_under_0.2s']} full stops under 0.2s, "
          f"{result['commas_under_0.1s']} commas under 0.1s")
    if "rate" in result:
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
    if result.get("requests_per_comma_sentence", 1.0) > 1.0:
        print(f"  made again for want of a plausible take: {result['requests_per_comma_sentence']:.2f} requests "
              f"per sentence with a comma ({result['comma_sentences']} such sentences)")


def _usable(clip: dict, measured: dict[str, dict], glitch_rate: float, min_words: int) -> bool:
    """A clip fit to be imitated: a cleanly aligned statement with a measured arousal."""
    item = measured.get(clip["id"])
    return not (
        item is None or clip["arousal"] is None or "?" in clip["tts_text"] or clip.get("sound")
        or len(item["words"]) < min_words or not word_gaps(item) or is_glitched(item, glitch_rate)
    )


def _candidates(voice: HeroVoice, measured: dict[str, dict], glitch_rate: float,
                target: float, count: int, highest: bool = False) -> list[dict]:
    """Reference clips worth trying for one level: clean statements near `target` arousal."""
    usable = [c for c in voice._references if _usable(c, measured, glitch_rate, min_words=5)]
    if highest:  # the shout: simply the most forceful clips there are
        return sorted(usable, key=lambda c: -c["arousal"])[:count]
    return sorted(usable, key=lambda c: abs(c["arousal"] - target))[:count]


def _joined_shouts(voice: HeroVoice, measured: dict[str, dict], glitch_rate: float,
                   count: int) -> list[dict]:
    """Joined references built from the hero's most forceful short clips, strongest first.

    Clips too short to be a reference on their own (under 3.2 s) are taken in
    order of arousal and grouped until each group is long enough. Lines that
    open with the same two words are used once, so no reference is one
    sentence pattern repeated.
    """
    # Not the very shortest: three one-second barks joined make a poor
    # reference (the output ignores them); two lines of two seconds work.
    short = sorted(
        (c for c in voice._clips.values()
         if 1.8 <= c["duration_s"] < 3.2 and c["category"] != "ping_2d" and voice.is_dry(c)
         and _usable(c, measured, glitch_rate, min_words=3)),
        key=lambda c: -c["arousal"],
    )
    if count <= 0:
        return []
    groups, group, openings = [], [], set()
    for clip in short:
        # "They took out Mina!", "They took out Silver!", ...: one of a kind is enough.
        opening = " ".join(clip["tts_text"].lower().split()[:2])
        if opening in openings:
            continue
        openings.add(opening)
        group.append(clip)
        if sum(c["duration_s"] for c in group) >= 3.4:
            groups.append(voice.reference([c["id"] for c in group]))
            group = []
            if len(groups) == count:
                break
    return groups


def audition(hero: str, gpt: Path, sovits: Path, also: list[str], count: int = 8,
             apply: bool = False, levels: tuple[int, ...] = (0, 1, 2)) -> dict:
    """Try candidate reference clips at each intensity level; print them ranked.

    `apply` records the top clean candidate of each level in
    data/dataset/<hero>/references.json, which HeroVoice uses for whatever
    heroes.py leaves unset: a working voice straight after training, before
    anyone has chosen clips by hand.
    """
    out = DATA_DIR / "samples" / hero / "audition"
    out.mkdir(parents=True, exist_ok=True)
    real = profile(hero)
    measured = {i["id"]: i for i in load_measurements(hero)}
    # Output lands below its reference (see heroes.py), so aim the references high.
    targets = (real["arousal_calm"] + 0.15, real["arousal_exclaimed"] + 0.45, None)
    # What the output should measure: the hero's own "." and "!", and for a
    # shout simply as much as the voice has.
    wanted = (real["arousal_calm"], real["arousal_exclaimed"] + 0.2, None)

    server = GsvServer(port=9881)
    server.start(hero, str(gpt), str(sovits))
    takes = []
    try:
        voice = HeroVoice(hero, lambda text, wav, ref_text, seed, takes, longest: server.takes(
            text, wav, ref_text, seed, takes, longest, speed=speed(hero), **sampling(hero)))
        configured = [c["id"] for c in voice.level_references]
        tried: dict[str, dict] = {}
        # `--also a+b` asks for clips a and b joined into one reference.
        extra = [voice.reference(i.split("+") if "+" in i else i) for i in also]
        for level in levels:
            clips = _candidates(voice, measured, real["glitch_rate"], targets[level] or 0.0,
                                count, highest=targets[level] is None)
            if level > 0:
                clips += _joined_shouts(voice, measured, real["glitch_rate"], count // 2)
            else:
                # Hero-select lines are the hero introducing themselves: the
                # most in-character delivery there is. Try the calm ones.
                clips += [c for c in voice._references
                          if "_select_" in c["id"] and "?" not in c["tts_text"]
                          and c["arousal"] is not None and abs(c["arousal"] - targets[0]) <= 0.5]
            # Requested extras are tried where they could belong: calm clips
            # as the default, forceful ones at the two raised levels.
            clips += [voice.level_references[level],
                      *(c for c in extra if c and ((c["arousal"] or 0.0) <= 0.3) == (level == 0))]
            original = voice.level_references[level]
            for clip in {c["id"]: c for c in clips}.values():
                tried[clip["id"]] = clip
                voice.level_references[level] = clip
                for n, line in enumerate(_AUDITION_LINES[level]):
                    for seed in _AUDITION_SEEDS:
                        take = f"L{level}-{len(takes):04d}"
                        audio, _ = voice.synthesise(line, seed)
                        (out / f"{take}.wav").write_bytes(audio)
                        takes.append({"id": take, "level": level, "clip": clip["id"],
                                      "wav": str(out / f"{take}.wav"), "text": speakable(line)})
            voice.level_references[level] = original
    finally:
        server.stop()

    score = arousal_scale(load_measurements(hero))
    results: dict[str, list[dict]] = {}
    by_clip: dict[tuple[int, str], list[dict]] = {}
    for item in _measure(out, takes):
        by_clip.setdefault((item["level"], item["clip"]), []).append(item)
    similarity, ceiling = _similarity(hero, out)
    for (level, clip_id), items in by_clip.items():
        clean = [i for i in items if not is_glitched(i, real["glitch_rate"])]
        arousal = [a for a in map(score, clean) if a is not None]
        commas = [gap for i in clean for between, gap in word_gaps(i) if _gap_kind(between) == "comma"]
        rates = [r for r in map(rate, clean) if r is not None]
        row = {
            "clip": clip_id,
            "reference_arousal": tried[clip_id]["arousal"],
            "text": tried[clip_id]["tts_text"],
            "seconds": tried[clip_id]["duration_s"],
            "glitched": len(items) - len(clean),
            "takes": len(items),
            "arousal": statistics.mean(arousal) if arousal else None,
            "arousal_spread": statistics.pstdev(arousal) if arousal else None,
            "gap_comma": statistics.median(commas) if commas else None,
            "commas_missed": sum(g < 0.1 for g in commas),
            "rate": statistics.median(rates) if rates else None,
            "similarity": statistics.mean(similarity[i["id"]] for i in items),
        }
        # Lower is better: distance from the wanted arousal (for a shout, the
        # shortfall from the hero's most forceful), glitches, missed commas,
        # and speech much faster or slower than the hero's own.
        if row["arousal"] is None or not row["rate"]:
            row["score"] = 99.0
        else:
            miss = (abs(row["arousal"] - wanted[level]) if wanted[level] is not None
                    else max(0.0, real["arousal_max"] - row["arousal"]))
            row["score"] = (
                miss
                + 2.0 * row["glitched"] / row["takes"]
                + 0.5 * row["commas_missed"] / max(1, len(commas))
                + abs(math.log(row["rate"] / real["rate"]))
                # Sounding less like the hero costs, and well below what
                # synthesis usually manages (about 0.06 under the real clips'
                # own score) costs dearly: a shout in somebody else's voice
                # is no use.
                + 2.0 * (ceiling - row["similarity"])
                + 10.0 * max(0.0, ceiling - 0.12 - row["similarity"])
            )
        results.setdefault(_LEVEL_KEYS[level], []).append(row)

    print(f"\n{hero}: real '.' {real['arousal_calm']:+.2f}, '!' {real['arousal_exclaimed']:+.2f} "
          f"(p90 {real['arousal_exclaimed_p90']:+.2f}), top {real['arousal_max']:+.2f}; "
          f"comma {real['gap_comma']:.2f}s; rate {real['rate']:.1f} letters/s")
    print(f"speaker similarity: real clips score {ceiling:.3f} against each other")
    for key, rows in results.items():
        rows.sort(key=lambda r: r["score"])
        print(f"\n{key}\n  score  out  (ref)   glitch  comma  rate   sim  secs  clip  |  text")
        for r in rows:
            mark = "*" if r["clip"] in configured else " "
            arousal = "  n/a" if r["arousal"] is None else f"{r['arousal']:+.2f}"
            comma = " n/a" if r["gap_comma"] is None else f"{r['gap_comma']:.2f}"
            pace = " n/a" if r["rate"] is None else f"{r['rate']:4.1f}"
            print(f" {mark}{r['score']:5.2f} {arousal} ({r['reference_arousal']:+.2f}) "
                  f"{r['glitched']:>2}/{r['takes']:<2}  {comma}  {pace}  {r['similarity']:.2f}  "
                  f"{r['seconds']:.1f}  {r['clip']}  |  {r['text'][:90]}")
    (out / "audition.json").write_text(json.dumps(results, indent=1))
    if apply and len(levels) == 3:
        chosen: dict = {}
        for key, rows in results.items():
            clean = [r for r in rows if r["glitched"] == 0 and r["arousal"] is not None] or rows
            best = clean[0]["clip"]
            chosen[key] = best.split("+") if "+" in best else best
        # Sentences keep about 0.3 s of the gap for themselves (word edges as
        # the aligner sees them); dlv-eval prints the exact figure afterwards.
        chosen["sentence_pause"] = round(max(0.05, real["gap_stop"] - 0.3), 2)
        path = DATA_DIR / "dataset" / hero / "references.json"
        path.write_text(json.dumps(chosen, indent=1))
        print(f"\n-> {path}: {chosen}")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--hero", default="ratking")
    parser.add_argument("--name", help="label for this run; also the sample folder")
    parser.add_argument("--gpt", type=Path)
    parser.add_argument("--sovits", type=Path)
    parser.add_argument("--fixed-reference", action="store_true",
                        help="use the calm default clip for every line, to isolate what the "
                             "model does with punctuation alone")
    parser.add_argument("--temperature", type=float,
                        help="how freely the model samples (default: the hero's own, 1.0 unless set)")
    parser.add_argument("--top-k", type=int, help="default: the hero's own, 15 unless set")
    parser.add_argument("--audition", action="store_true",
                        help="try candidate reference clips for each intensity level")
    parser.add_argument("--also", default="",
                        help="with --audition: extra clip ids to try (calm ones as the default, "
                             "forceful ones for '!' and '!!'), comma-separated; a+b tries clips a "
                             "and b joined into one reference")
    parser.add_argument("--apply", action="store_true",
                        help="with --audition: save the top candidates as the hero's references "
                             "(used for anything heroes.py does not set)")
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
    typed = [t.strip() for t in _LINES.read_text(encoding="utf-8").splitlines() if t.strip()]
    voice_check(args.hero, DATA_DIR / "samples" / args.hero / args.name, typed)


if __name__ == "__main__":
    main()

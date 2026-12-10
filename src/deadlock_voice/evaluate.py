"""Check, by measurement, that the model does what punctuation asks.

    uv run dlv-eval --name v2 [--gpt X.ckpt --sovits Y.pth] [--fixed-reference]

Synthesises eval/prosody_lines.txt several times (generation is random, and
one take says little), force-aligns the result, and reports:

  * glitches: takes where words are crammed together faster than the hero
    ever speaks, the usual way this model fails;
  * how long the silence is at commas, at full stops, and where nothing is
    written (the real recordings: about 0.08 s unmarked, 0.56 s at a stop);
  * how forceful "!" lines come out compared with the same words ending in
    ".", and how forceful "!!" / ALL CAPS lines are, on the arousal scale
    fitted to the hero's real clips (Rat King: "." median -0.46, "!" +0.85).

It measures control and stability, not how good the voice sounds. Samples land
in data/samples/<hero>/<name>/ for listening.
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

from .dataset import speakable
from .gsv import MODELS_DIR, GsvServer, _run
from .paths import DATA_DIR, PROJECT_ROOT
from .prosody import arousal_scale, load_measurements, word_gaps
from .voice import HeroVoice, intensity

_LINES = PROJECT_ROOT / "eval" / "prosody_lines.txt"
_SCRIPTS = PROJECT_ROOT / "scripts"
SEEDS = (11, 22, 33, 44)

# Rat King's fastest real line runs at 19.7 letters per second. Three words in
# a row above this is speech nobody produced: skipped or smeared words.
_GLITCH_LETTERS_PER_SECOND = 25.0


def is_glitched(item: dict) -> bool:
    words = item["words"]
    if not words:
        return True
    for k in range(len(words) - 2):
        window = words[k : k + 3]
        seconds = max(window[-1]["end"] - window[0]["start"], 0.01)
        if sum(len(w["w"]) for w in window) / seconds > _GLITCH_LETTERS_PER_SECOND:
            return True
    return False


def evaluate(hero: str, name: str, gpt: Path, sovits: Path, mood_references: bool,
             temperature: float = 1.0, top_k: int = 15) -> dict:
    typed = [t.strip() for t in _LINES.read_text(encoding="utf-8").splitlines() if t.strip()]
    texts = [speakable(t) for t in typed]
    out = DATA_DIR / "samples" / hero / name
    out.mkdir(parents=True, exist_ok=True)

    # Through the same code path the chat window uses, on a server of its own
    # so a running chat window is left alone.
    server = GsvServer(port=9881)
    server.start(hero, str(gpt), str(sovits))
    try:
        voice = HeroVoice(
            hero,
            lambda text, wav, ref_text, seed: server.tts(text, wav, ref_text, seed, temperature, top_k),
            mood_references,
        )
        for n, text in enumerate(typed, 1):
            for seed in SEEDS:
                audio, _ = voice.synthesise(text, seed)
                (out / f"{n:02d}-s{seed}.wav").write_bytes(audio)
    finally:
        server.stop()

    (out / "prosody_in.jsonl").write_text("\n".join(
        json.dumps({"id": f"{n:02d}-s{seed}", "line": n, "seed": seed,
                    "wav": str(out / f"{n:02d}-s{seed}.wav"), "text": text})
        for n, text in enumerate(texts, 1) for seed in SEEDS) + "\n")
    _run(str(_SCRIPTS / "gsv_prosody.py"), str(out / "prosody_in.jsonl"), str(out / "prosody.jsonl"))
    items = [json.loads(l) for l in (out / "prosody.jsonl").read_text().splitlines()]

    glitched = [i for i in items if is_glitched(i)]
    clean = [i for i in items if not is_glitched(i)]

    # Pauses are judged on clean takes only: a glitch has no meaningful timing.
    gaps: dict[str, list[float]] = {"unmarked": [], "comma": [], "stop": []}
    for item in clean:
        for between, gap in word_gaps(item):
            kind = "stop" if any(m in between for m in ".!?") else "comma" if "," in between else "unmarked"
            gaps[kind].append(gap)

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

    result = {
        "name": name,
        "takes": len(items),
        "glitched": len(glitched),
        "glitched_ids": [i["id"] for i in glitched],
        "gap_unmarked": statistics.median(gaps["unmarked"]),
        "gap_comma": statistics.median(gaps["comma"]),
        "gap_stop": statistics.median(gaps["stop"]),
        "stops_under_0.2s": f"{sum(g < 0.2 for g in gaps['stop'])}/{len(gaps['stop'])}",
        "commas_under_0.1s": f"{sum(g < 0.1 for g in gaps['comma'])}/{len(gaps['comma'])}",
        "arousal_calm": statistics.mean(a for a, _ in pairs),
        "arousal_exclaimed": statistics.mean(b for _, b in pairs),
        "pairs_louder": f"{sum(b > a for a, b in pairs)}/{len(pairs)}",
        "arousal_shouted": statistics.mean(shouted) if shouted else None,
    }
    (out / "metrics.json").write_text(json.dumps(result, indent=1))
    return result


def report(result: dict) -> None:
    print(f"\n{result['name']}")
    print(f"  glitched takes: {result['glitched']}/{result['takes']}")
    print(f"  silence (median): unmarked {result['gap_unmarked']:.2f}s, "
          f"comma {result['gap_comma']:.2f}s, full stop {result['gap_stop']:.2f}s")
    print(f"  missed pauses: {result['stops_under_0.2s']} full stops under 0.2s, "
          f"{result['commas_under_0.1s']} commas under 0.1s")
    shouted = result["arousal_shouted"]
    print(f"  arousal: '.' {result['arousal_calm']:+.2f}, '!' {result['arousal_exclaimed']:+.2f}, "
          f"'!!'/CAPS {'n/a' if shouted is None else format(shouted, '+.2f')}; "
          f"'!' more forceful than '.' in {result['pairs_louder']} pairs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--hero", default="ratking")
    parser.add_argument("--name", required=True, help="label for this run; also the sample folder")
    parser.add_argument("--gpt", type=Path)
    parser.add_argument("--sovits", type=Path)
    parser.add_argument("--fixed-reference", action="store_true",
                        help="use the calm default clip for every line, to isolate what the "
                             "model does with punctuation alone")
    parser.add_argument("--temperature", type=float, default=1.0)
    parser.add_argument("--top-k", type=int, default=15)
    args = parser.parse_args()
    report(evaluate(
        args.hero, args.name,
        # Absolute: the synthesis script runs from the GPT-SoVITS checkout.
        (args.gpt or MODELS_DIR / args.hero / "gpt.ckpt").resolve(),
        (args.sovits or MODELS_DIR / args.hero / "sovits.pth").resolve(),
        mood_references=not args.fixed_reference,
        temperature=args.temperature, top_k=args.top_k,
    ))


if __name__ == "__main__":
    main()

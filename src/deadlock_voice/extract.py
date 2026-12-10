"""Mine a hero's voice lines + subtitles out of the Deadlock install.

    dlv-extract --hero ratking

Produces, under data/dataset/<hero>/:
    wavs/<clip>.wav   44.1 kHz mono PCM, one per subtitled voice line
    manifest.jsonl    one JSON object per clip: id, wav, text, category, duration_s
    lexicon.json      every word the hero says -> the clips that contain it

How the pairing works: subtitles live loose on disk in
`resource/localization/citadel_generated_vo/citadel_generated_vo_english.txt`,
keyed like `ratking_be_careful_01_hero_3d`. The audio is
`sounds/vo/ratking/ratking_be_careful_01.vsnd_c` inside pak01. The key is the
audio file's name plus a mixer suffix (`_hero_3d`, `_ping_2d`, `_ability_3d`,
...), so each key maps to the audio file whose name is its longest `_` prefix.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import wave
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .paths import DATA_DIR, find_game_dir
from .s2v import export_sounds

SAMPLE_RATE = 44100
_TOKEN_LINE = re.compile(r'^\s*"([^"]+)"\s+"(.*)"\s*$')
_WORD = re.compile(r"[a-z]+(?:'[a-z]+)*")
_TYPOGRAPHY = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "…": "..."})


def read_subtitles(game_dir: Path, hero: str, language: str = "english") -> dict[str, str]:
    """Return {subtitle key: text} for every generated-VO line spoken by `hero`."""
    path = (
        game_dir / "resource/localization/citadel_generated_vo"
        / f"citadel_generated_vo_{language}.txt"
    )
    subtitles: dict[str, str] = {}
    with path.open(encoding="utf-8-sig") as f:
        for line in f:
            m = _TOKEN_LINE.match(line.rstrip("\r\n"))
            if m and m.group(1).startswith(f"{hero}_"):
                subtitles[m.group(1)] = m.group(2).replace('\\"', '"')
    return subtitles


def clean_text(raw: str) -> str | None:
    """Normalise a subtitle for TTS training; None if the line isn't speech."""
    text = raw.translate(_TYPOGRAPHY)
    text = re.sub(r"\s+", " ", text).strip()
    # Stage directions such as "<BATTLE CRY>" have no transcribable words.
    if not text or re.fullmatch(r"<[^>]*>", text):
        return None
    return text


def match_audio(
    subtitles: dict[str, str], stems: set[str]
) -> tuple[dict[str, tuple[str, str]], list[str]]:
    """Pair subtitle keys with audio by longest-prefix match on the key.

    Returns ({audio stem: (mixer suffix, raw text)}, [keys with no audio]).
    """
    matched: dict[str, tuple[str, str]] = {}
    orphans: list[str] = []
    for key, text in subtitles.items():
        parts = key.split("_")
        for end in range(len(parts) - 1, 0, -1):
            stem = "_".join(parts[:end])
            if stem in stems:
                # A few clips carry two keys (e.g. _ability_3d and _ult_3d)
                # with identical text; the first one wins.
                matched.setdefault(stem, ("_".join(parts[end:]), text))
                break
        else:
            orphans.append(key)
    return matched, orphans


def to_wav(src: Path, dst: Path) -> float:
    """Transcode `src` to mono PCM wav at SAMPLE_RATE; return its duration in seconds."""
    if not dst.is_file() or dst.stat().st_mtime < src.stat().st_mtime:
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(src),
             "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", str(dst)],
            check=True,
        )
    with wave.open(str(dst), "rb") as w:
        return w.getnframes() / w.getframerate()


def extract(hero: str, game_dir: Path, out_root: Path = DATA_DIR) -> Path:
    raw_dir = out_root / "raw"
    dataset_dir = out_root / "dataset" / hero
    wav_dir = dataset_dir / "wavs"
    wav_dir.mkdir(parents=True, exist_ok=True)

    subtitles = read_subtitles(game_dir, hero)
    if not subtitles:
        raise SystemExit(f"No subtitles found for hero codename '{hero}'")

    vo_path = f"sounds/vo/{hero}/"
    print(f"Exporting {vo_path} from pak01 ...")
    export_sounds(game_dir / "pak01_dir.vpk", vo_path, raw_dir)

    sources = {
        p.stem: p
        for p in (raw_dir / vo_path).rglob("*")
        if p.suffix in (".mp3", ".wav")
    }
    matched, orphans = match_audio(subtitles, set(sources))

    clips = []
    for stem, (category, raw_text) in sorted(matched.items()):
        text = clean_text(raw_text)
        if text is not None:
            clips.append({"id": stem, "text": text, "raw_text": raw_text, "category": category})

    print(f"Transcoding {len(clips)} clips to wav ...")
    with ThreadPoolExecutor(max_workers=8) as pool:
        durations = pool.map(
            lambda c: to_wav(sources[c["id"]], wav_dir / f"{c['id']}.wav"), clips
        )
        for clip, duration in zip(clips, durations):
            clip["wav"] = f"wavs/{clip['id']}.wav"
            clip["duration_s"] = round(duration, 3)

    with (dataset_dir / "manifest.jsonl").open("w", encoding="utf-8") as f:
        for clip in clips:
            f.write(json.dumps(clip, ensure_ascii=False) + "\n")

    lexicon: dict[str, list[str]] = defaultdict(list)
    for clip in clips:
        for word in sorted(set(_WORD.findall(clip["text"].lower()))):
            lexicon[word].append(clip["id"])
    (dataset_dir / "lexicon.json").write_text(
        json.dumps(dict(sorted(lexicon.items())), indent=1), encoding="utf-8"
    )

    total = sum(c["duration_s"] for c in clips)
    by_category = Counter()
    for c in clips:
        by_category[c["category"]] += c["duration_s"]
    print(f"\n{hero}: {len(clips)} clips, {total / 60:.1f} min, {len(lexicon)} distinct words")
    for category, seconds in by_category.most_common():
        print(f"  {category:<18} {seconds / 60:5.1f} min")
    print(f"  unsubtitled audio skipped: {len(sources) - len(matched)}")
    print(f"  subtitle keys without audio: {len(orphans)}")
    print(f"-> {dataset_dir}")
    return dataset_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--hero", default="ratking", help="hero codename as used in game files")
    parser.add_argument("--game-dir", type=Path, help=".../Deadlock/game/citadel (auto-detected)")
    args = parser.parse_args()
    extract(args.hero, args.game_dir or find_game_dir())


if __name__ == "__main__":
    main()

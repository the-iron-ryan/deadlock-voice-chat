"""Mine a hero's voice lines + subtitles out of the Deadlock install.

    dlv-extract --hero ratking

Produces, under data/dataset/<hero>/:
    wavs/<clip>.wav   44.1 kHz mono PCM, one per subtitled voice line
    manifest.jsonl    one JSON object per clip: id, wav, text, category, duration_s
    sounds.jsonl      clips that are a sound, not words ("<laughs>"), or words the
                      subtitle does not give ("Speaks Japanese"): id, wav, sound, ...
    lexicon.json      every word the hero says -> the clips that contain it

and data/game_terms.json: hero names, item names, and how many heroes say
each word, so every hero's spell checker knows the whole game's vocabulary.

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
_DIRECTION = re.compile(r"<[^>]*>|\*[^*]+\*")
# "They took out McGinnis! / (alt with Maggie)"
_WRITERS_NOTE = re.compile(r"\s*/\s*\(.*\)\s*$")
# A line in another language is subtitled with a note, not its words:
# "Speaks Japanese" (532 of Yamato's lines), "Speaks spanish", "Speaks French".
_OTHER_LANGUAGE = re.compile(r"speaks \w+\.?", re.IGNORECASE)

# Sinclair is two people in one body, each with their own lines: the folder
# sounds/vo/magician/ holds magician_henry_* and magician_savannah_*. Each is
# a voice of its own here: codename -> (folder, what its clips' names start
# with). `magician` is Henry, whose voice a match begins with. In their lines,
# words in brackets are what the other one says before or after, which is not
# in the clip ("(Allow us to be of service) Us? I'll be doing 90% of the work").
SPEAKERS = {
    "magician": ("magician", "magician_henry_"),
    "magician_savannah": ("magician", "magician_savannah_"),
}
_PARTNERS_WORDS = re.compile(r"\([^)]*\)")


def read_subtitles(game_dir: Path, hero: str, language: str = "english") -> dict[str, str]:
    """Return {subtitle key: text} for every generated-VO line whose key starts with `hero`_."""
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


def clean_text(raw: str) -> tuple[str | None, str | None]:
    """Split a subtitle into (words spoken, sound made); either may be None.

    Subtitles describe sounds as stage directions: "<laughs>", "*sigh*",
    occasionally in the middle of a spoken line ("<scoffs> Ok."). Those are
    not words, so they are taken out of the transcript and reported separately.
    So is a line whose whole subtitle says it is in another language: what is
    said is not written down, and "Speaks Japanese" is not a transcript.
    """
    text = raw.translate(_TYPOGRAPHY)
    if _OTHER_LANGUAGE.fullmatch(text.strip()):
        return None, text.strip().lower()
    sounds = [m.strip("<>* ") for m in _DIRECTION.findall(text)]
    text = _DIRECTION.sub(" ", text)
    text = _WRITERS_NOTE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    has_words = re.search(r"[A-Za-z0-9]", text) is not None
    return (text if has_words else None), ("; ".join(sounds) or None)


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

    folder, prefix = SPEAKERS.get(hero, (hero, hero + "_"))
    subtitles = read_subtitles(game_dir, prefix.rstrip("_"))
    if not subtitles:
        raise SystemExit(f"No subtitles found for hero codename '{hero}'")
    if hero in SPEAKERS:
        subtitles = {key: _PARTNERS_WORDS.sub(" ", text) for key, text in subtitles.items()}

    vo_path = f"sounds/vo/{folder}/"
    print(f"Exporting {vo_path} from pak01 ...")
    export_sounds(game_dir / "pak01_dir.vpk", vo_path, raw_dir)

    sources = {
        p.stem: p
        for p in (raw_dir / vo_path).rglob("*")
        if p.suffix in (".mp3", ".wav")
    }
    matched, orphans = match_audio(subtitles, set(sources))

    clips, sounds = [], []
    for stem, (category, raw_text) in sorted(matched.items()):
        text, sound = clean_text(raw_text)
        if text is not None:
            clip = {"id": stem, "text": text, "raw_text": raw_text, "category": category}
            if sound:
                clip["sound"] = sound  # words and a sound in one clip: not for training
            clips.append(clip)
        elif sound:
            sounds.append({"id": stem, "sound": sound, "category": category})

    print(f"Transcoding {len(clips) + len(sounds)} clips to wav ...")
    with ThreadPoolExecutor(max_workers=8) as pool:
        durations = pool.map(
            lambda c: to_wav(sources[c["id"]], wav_dir / f"{c['id']}.wav"), clips + sounds
        )
        for clip, duration in zip(clips + sounds, durations):
            clip["wav"] = f"wavs/{clip['id']}.wav"
            clip["duration_s"] = round(duration, 3)

    for name, rows in (("manifest.jsonl", clips), ("sounds.jsonl", sounds)):
        with (dataset_dir / name).open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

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
    print(f"  sounds without words (sounds.jsonl): {len(sounds)}")
    print(f"  unsubtitled audio skipped: {len(sources) - len(matched)}")
    print(f"  subtitle keys without audio: {len(orphans)}")
    print(f"-> {dataset_dir}")
    return dataset_dir


def _tokens(path: Path) -> dict[str, str]:
    """Every `"key" "value"` pair in a Valve localisation file."""
    tokens = {}
    with path.open(encoding="utf-8-sig") as f:
        for line in f:
            m = _TOKEN_LINE.match(line.rstrip("\r\n"))
            if m:
                tokens[m.group(1)] = m.group(2).replace('\\"', '"')
    return tokens


def write_game_terms(game_dir: Path, out_root: Path = DATA_DIR) -> Path:
    """Write data/game_terms.json: the vocabulary shared by the whole game.

        heroes   codename -> display name, for every hero with voice lines
        items    shop item names
        spoken   word -> how many different heroes say it

    One hero's own lines never mention every hero and item. With this, each
    hero's spell checker accepts "Vindicta" or "rejuv" whether or not that
    hero happens to say it.
    """
    localisation = game_dir / "resource" / "localization"
    names = _tokens(localisation / "citadel_gc_hero_names" / "citadel_gc_hero_names_english.txt")
    items = _tokens(localisation / "citadel_gc_mod_names" / "citadel_gc_mod_names_english.txt")
    lines = _tokens(localisation / "citadel_generated_vo" / "citadel_generated_vo_english.txt")

    all_heroes = {
        key[len("hero_"):-len(":n")]: name
        for key, name in names.items()
        if re.fullmatch(r"hero_[a-z0-9]+:n", key)
    }
    said: dict[str, set[str]] = defaultdict(set)
    speakers = sorted(all_heroes, key=len, reverse=True)
    for key, raw in lines.items():
        hero = next((h for h in speakers if key.startswith(h + "_")), None)
        text, _ = clean_text(raw)
        if hero and text:
            for word in _WORD.findall(text.lower()):
                said[word].add(hero)

    voiced = {h for heroes in said.values() for h in heroes}
    terms = {
        "heroes": {h: all_heroes[h] for h in sorted(voiced)},
        "items": sorted({
            name for key, name in items.items()
            if key.startswith("upgrade_") and "/" not in key and not key.endswith("_search")
        }),
        "spoken": {word: len(heroes) for word, heroes in sorted(said.items())},
    }
    path = out_root / "game_terms.json"
    path.write_text(json.dumps(terms, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--hero", default="ratking", help="hero codename as used in game files")
    parser.add_argument("--game-dir", type=Path, help=".../Deadlock/game/citadel (auto-detected)")
    args = parser.parse_args()
    game_dir = args.game_dir or find_game_dir()
    extract(args.hero, game_dir)
    write_game_terms(game_dir)


if __name__ == "__main__":
    main()

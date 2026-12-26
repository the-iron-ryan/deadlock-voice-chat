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
import re
import subprocess
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config
from .audio import read_wav
from .dataset import GAME_TERMS_FILE, WORD, GameTerms, ManifestRow, dataset_dir
from .files import write_json, write_jsonl
from .paths import DATA_DIR, find_game_dir
from .s2v import export_sounds

SETTINGS = config.load("release")["extraction"]
SAMPLE_RATE: int = SETTINGS["sample_rate_hz"]
TRANSCODE_THREADS: int = SETTINGS["transcode_threads"]

# Codename -> (folder under sounds/vo/, what its clips' names start with), for
# a hero who shares a folder with another speaker. In their lines, words in
# brackets are what the other one says before or after, which is not in the
# clip ("(Allow us to be of service) Us? I'll be doing 90% of the work").
SPEAKERS: dict[str, tuple[str, str]] = {
    hero: (speaker["folder"], speaker["prefix"]) for hero, speaker in SETTINGS["speakers"].items()
}
PARTNERS_WORDS: re.Pattern[str] = re.compile(r"\([^)]*\)")

TOKEN_LINE: re.Pattern[str] = re.compile(r'^\s*"([^"]+)"\s+"(.*)"\s*$')
TYPOGRAPHY: dict[int, str] = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "…": "..."})
STAGE_DIRECTION: re.Pattern[str] = re.compile(r"<[^>]*>|\*[^*]+\*")
# "They took out McGinnis! / (alt with Maggie)"
WRITERS_NOTE: re.Pattern[str] = re.compile(r"\s*/\s*\(.*\)\s*$")
# A line in another language is subtitled with a note, not its words:
# "Speaks Japanese" (532 of Yamato's lines), "Speaks spanish", "Speaks French".
OTHER_LANGUAGE: re.Pattern[str] = re.compile(r"speaks \w+\.?", re.IGNORECASE)


def localisation_file(game_dir: Path, name: str) -> Path:
    """The English file of one of the game's localisation tables, such as `citadel_generated_vo`."""
    return game_dir / "resource" / "localization" / name / f"{name}_english.txt"


def read_tokens(path: Path) -> dict[str, str]:
    """Every `"key" "value"` pair in a Valve localisation file."""
    tokens: dict[str, str] = {}
    with path.open(encoding="utf-8-sig") as f:
        for line in f:
            m = TOKEN_LINE.match(line.rstrip("\r\n"))
            if m:
                tokens[m.group(1)] = m.group(2).replace('\\"', '"')
    return tokens


def read_subtitles(game_dir: Path, hero: str) -> dict[str, str]:
    """Return {subtitle key: text} for every generated-VO line whose key starts with `hero`_."""
    lines = read_tokens(localisation_file(game_dir, "citadel_generated_vo"))
    return {key: text for key, text in lines.items() if key.startswith(f"{hero}_")}


def clean_text(raw: str) -> tuple[str | None, str | None]:
    """Split a subtitle into (words spoken, sound made); either may be None.

    Subtitles describe sounds as stage directions: "<laughs>", "*sigh*",
    occasionally in the middle of a spoken line ("<scoffs> Ok."). Those are
    not words, so they are taken out of the transcript and reported separately.
    So is a line whose whole subtitle says it is in another language: what is
    said is not written down, and "Speaks Japanese" is not a transcript.
    """
    text = raw.translate(TYPOGRAPHY)
    if OTHER_LANGUAGE.fullmatch(text.strip()):
        return None, text.strip().lower()
    sounds = [m.strip("<>* ") for m in STAGE_DIRECTION.findall(text)]
    text = STAGE_DIRECTION.sub(" ", text)
    text = WRITERS_NOTE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    has_words = re.search(r"[A-Za-z0-9]", text) is not None
    return (text if has_words else None), ("; ".join(sounds) or None)


def match_audio(
    subtitles: dict[str, str], stems: set[str]
) -> tuple[dict[str, tuple[str, str]], list[str]]:
    """Pair subtitle keys with audio by longest-prefix match on the key.

    Returns
    -------
    tuple[dict[str, tuple[str, str]], list[str]]
        {audio stem: (mixer suffix, raw text)}, and the keys that have no audio.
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
    return read_wav(dst.read_bytes()).seconds


def extract(hero: str, game_dir: Path) -> Path:
    """Write the hero's dataset from the game in `game_dir`, and return its folder.

    Raises
    ------
    SystemExit
        If the game has no subtitles for this codename.
    """
    raw_dir = DATA_DIR / "raw"
    out_dir = dataset_dir(hero)
    wav_dir = out_dir / "wavs"
    wav_dir.mkdir(parents=True, exist_ok=True)

    folder, prefix = SPEAKERS.get(hero, (hero, hero + "_"))
    subtitles = read_subtitles(game_dir, prefix.rstrip("_"))
    if not subtitles:
        raise SystemExit(f"No subtitles found for hero codename '{hero}'")
    if hero in SPEAKERS:
        subtitles = {key: PARTNERS_WORDS.sub(" ", text) for key, text in subtitles.items()}

    vo_path = f"sounds/vo/{folder}/"
    print(f"Exporting {vo_path} from pak01 ...")
    export_sounds(game_dir / "pak01_dir.vpk", vo_path, raw_dir)

    sources = {
        p.stem: p
        for p in (raw_dir / vo_path).rglob("*")
        if p.suffix in (".mp3", ".wav")
    }
    matched, orphans = match_audio(subtitles, set(sources))

    clips: list[ManifestRow] = []
    sounds: list[ManifestRow] = []
    for stem, (category, raw_text) in sorted(matched.items()):
        text, sound = clean_text(raw_text)
        if text is not None:
            clip: ManifestRow = {"id": stem, "text": text, "raw_text": raw_text, "category": category}
            if sound:
                clip["sound"] = sound  # words and a sound in one clip: not for training
            clips.append(clip)
        elif sound:
            sounds.append({"id": stem, "sound": sound, "category": category})

    def transcode(clip: ManifestRow) -> float:
        return to_wav(sources[clip["id"]], wav_dir / f"{clip['id']}.wav")

    print(f"Transcoding {len(clips) + len(sounds)} clips to wav ...")
    with ThreadPoolExecutor(max_workers=TRANSCODE_THREADS) as pool:
        for clip, duration in zip(clips + sounds, pool.map(transcode, clips + sounds)):
            clip["wav"] = f"wavs/{clip['id']}.wav"
            clip["duration_s"] = round(duration, 3)

    write_jsonl(out_dir / "manifest.jsonl", clips)
    write_jsonl(out_dir / "sounds.jsonl", sounds)

    lexicon: dict[str, list[str]] = defaultdict(list)
    for clip in clips:
        for word in sorted(set(WORD.findall(clip["text"].lower()))):
            lexicon[word].append(clip["id"])
    write_json(out_dir / "lexicon.json", dict(sorted(lexicon.items())))

    total = sum(c["duration_s"] for c in clips)
    by_category: Counter[str] = Counter()
    for c in clips:
        by_category[c["category"]] += c["duration_s"]
    print(f"\n{hero}: {len(clips)} clips, {total / 60:.1f} min, {len(lexicon)} distinct words")
    for category, seconds in by_category.most_common():
        print(f"  {category:<18} {seconds / 60:5.1f} min")
    print(f"  sounds without words (sounds.jsonl): {len(sounds)}")
    print(f"  unsubtitled audio skipped: {len(sources) - len(matched)}")
    print(f"  subtitle keys without audio: {len(orphans)}")
    print(f"-> {out_dir}")
    return out_dir


def write_game_terms(game_dir: Path) -> Path:
    """Write data/game_terms.json: the vocabulary shared by the whole game.

        heroes   codename -> display name, for every hero with voice lines
        items    shop item names
        spoken   word -> how many different heroes say it

    One hero's own lines never mention every hero and item. With this, each
    hero's spell checker accepts "Vindicta" or "rejuv" whether or not that
    hero happens to say it.
    """
    names = read_tokens(localisation_file(game_dir, "citadel_gc_hero_names"))
    items = read_tokens(localisation_file(game_dir, "citadel_gc_mod_names"))
    lines = read_tokens(localisation_file(game_dir, "citadel_generated_vo"))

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
            for word in WORD.findall(text.lower()):
                said[word].add(hero)

    voiced = {h for heroes in said.values() for h in heroes}
    terms: GameTerms = {
        "heroes": {h: all_heroes[h] for h in sorted(voiced)},
        "items": sorted({
            name for key, name in items.items()
            if key.startswith("upgrade_") and "/" not in key and not key.endswith("_search")
        }),
        "spoken": {word: len(heroes) for word, heroes in sorted(said.items())},
    }
    write_json(GAME_TERMS_FILE, terms)
    return GAME_TERMS_FILE


def main() -> None:
    """Run `dlv-extract`: one hero's dataset, and the game's shared vocabulary."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--hero", default="ratking", help="hero codename as used in game files")
    parser.add_argument("--game-dir", type=Path, help=".../Deadlock/game/citadel (auto-detected)")
    args = parser.parse_args()
    game_dir = args.game_dir or find_game_dir()
    extract(args.hero, game_dir)
    write_game_terms(game_dir)


if __name__ == "__main__":
    main()

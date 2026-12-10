"""Show how GPT-SoVITS's English front end pronounces words.

    tools/gsv-venv/bin/python scripts/gsv_g2p.py words.txt [--all]

`words.txt` holds one word per line, cased as it is written (a capitalised
word may be looked up in the name dictionary). Prints `word  source  phonemes`
for every word the front end has to guess at; `--all` also prints dictionary
hits. Sources:

    cmu       CMUdict or an override from pronunciations.rep
    name      the name dictionary (capitalised words only)
    letters   spelled out letter by letter (unknown words of 1-3 letters)
    split     cut into known words ("goodfellas" -> good + fellas)
    guess     the neural letter-to-sound model

Run from anywhere; needs the GPT-SoVITS environment (scripts/setup_gptsovits.sh).
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GSV = ROOT / "tools" / "GPT-SoVITS"
os.chdir(GSV)
sys.path[:0] = [str(GSV), str(GSV / "GPT_SoVITS")]

import wordsegment  # noqa: E402
from text.english import _g2p  # noqa: E402


def source(word: str) -> str:
    lower = word.lower()
    if lower in _g2p.cmu:
        return "cmu"
    if word.istitle() and lower in _g2p.namedict:
        return "name"
    if len(lower) <= 3:
        return "letters"
    if lower.endswith("'s"):
        return source(word[:-2])
    return "split" if len(wordsegment.segment(lower)) > 1 else "guess"


def main() -> None:
    show_all = "--all" in sys.argv
    path = next(a for a in sys.argv[1:] if not a.startswith("--"))
    for word in Path(path).read_text(encoding="utf-8").split():
        kind = source(word)
        if kind == "cmu" and not show_all:
            continue
        note = ""
        if kind == "split":
            note = " (" + "+".join(wordsegment.segment(word.lower())) + ")"
        print(f"{word}\t{kind}{note}\t{' '.join(_g2p.qryword(word))}")


if __name__ == "__main__":
    main()

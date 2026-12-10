# Deadlock character voice mod

Type a chat message, hear it in your hero's voice.

It runs outside the game for now: a local web page where you pick a hero and
type. The heroes it can speak as are listed in
[src/deadlock_voice/heroes.py](src/deadlock_voice/heroes.py); who each one is
and how their voice was set up is in [docs/heroes/](docs/heroes/). Hooking it to in-game chat is a later step. Background, model choice and
open questions are in [docs/research.md](docs/research.md).

## How a message becomes audio

1. Chat shorthand is expanded ("gg" → "good game") and spelling is corrected
   by a checker that knows the game's vocabulary: the hero's own words
   ("crumbun" → "crumbum") plus every hero name, item name and term the cast
   shares. Stretched words are cut back ("noooo" → "no").
2. If the result is a line the hero already says in the game, the original
   recording is played.
3. Otherwise a GPT-SoVITS model fine-tuned on the hero's voice lines
   synthesises it one sentence at a time, each imitating a reference clip
   chosen for that sentence's intensity. Sentences containing a game-only word
   ("crumbum") use a clip where the hero says that word.
4. Laughter ("hahaha", "lol") is synthesised, unless the hero has a recorded
   laugh configured: The Doorman answers any laugh with his own long one.

## Punctuation is the control

| You type | You get |
|---|---|
| `,` | a short pause (about 0.2 s) |
| `.` or `...` | a sentence pause (about 0.6 s) |
| `!` | a raised voice |
| `!!` or ALL CAPS | a full shout |

`You suck. You're the worst. I HATE YOU!!` starts level and ends shouting.

## Setup

Needs `uv`, `ffmpeg`, `git`, Deadlock installed through Steam, and an AMD GPU
with working ROCm support in the kernel driver (developed on an RX 7900 XTX).
An NVIDIA card would need a different PyTorch build in the setup script.

```sh
uv sync
uv run dlv-extract --hero ratking     # voice lines + subtitles out of the game, ~10 s
scripts/setup_gptsovits.sh            # GPT-SoVITS + PyTorch ROCm + base models, ~16 GB
uv run dlv-train --hero ratking       # measure delivery, relabel, fine-tune: roughly 45 minutes
uv run dlv-chat                       # then open http://127.0.0.1:8765
uv run dlv-eval --name check          # optional: measure pauses, intensity and glitches
```

Extracted audio and trained weights are not in the repository (they are
Valve's), so on a fresh clone the extract and train steps are repeated for
every hero in `heroes.py`. `--hero` takes the codename the game files use
(`viper` for Vyper, `priest` for Venator, ...).

`dlv-chat` works before training too; it then uses the untrained base model
(the page says so), which copies the timbre of a reference clip but not the
accent.

## Adding a hero

1. `uv run dlv-extract --hero <codename>`. Codenames are the folder names
   under `sounds/vo/` in the game archive; `data/game_terms.json` (written by
   the extract step) maps them to display names.
2. See how the front end reads the hero's unusual words and fix the wrong
   ones in `pronunciations.rep` *before* training (below).
3. `uv run dlv-train --hero <codename>`. Train one hero at a time: two runs
   do not fit in 24 GiB of video memory.
4. `uv run dlv-eval --hero <codename> --audition` tries candidate reference
   clips for each intensity level and ranks them. Put the winners in
   `heroes.py`.
5. `uv run dlv-eval --hero <codename> --name check` confirms pauses,
   intensity, speaker similarity and intelligibility, and prints the
   `sentence_pause` that matches the hero's own full stop.

## What goes where

| Path | Contents |
|---|---|
| `src/deadlock_voice/extract.py` | Game files → `data/dataset/<hero>/` (wavs, `manifest.jsonl`, `lexicon.json`) |
| `src/deadlock_voice/gsv.py` | Drives GPT-SoVITS: dataset prep, training, its HTTP server |
| `src/deadlock_voice/text.py` | Shorthand table and game-aware spell checker |
| `src/deadlock_voice/prosody.py`, `scripts/gsv_prosody.py` | Measures how each clip is delivered and relabels its transcript to match |
| `src/deadlock_voice/heroes.py` | The hero list: display name, reference clips, sentence pause, recorded laugh |
| `src/deadlock_voice/voice.py` | The replay / sentence-split / reference-pick / synthesise pipeline |
| `src/deadlock_voice/evaluate.py` | `dlv-eval`: checks the model obeys punctuation; auditions reference clips |
| `docs/heroes/` | Per hero: who they are (from the Deadlock wiki), how they talk, and what was configured because of it |
| `src/deadlock_voice/server.py`, `web/` | The chat page and `POST /api/speak` |
| `src/deadlock_voice/pronunciations.rep` | Phoneme overrides for words the TTS front end gets wrong |
| `scripts/gsv_g2p.py`, `scripts/gsv_phones.py` | What the front end makes of a word, and what the actors actually say |
| `eval/chat_lines.txt`, `scripts/gsv_synth.py` | Fixed test sentences and a batch synthesiser for comparing models |
| `scripts/train_detached.sh` | Runs a long job so that it survives the terminal that started it |
| `data/`, `models/`, `tools/` | Git-ignored: extracted audio, trained weights, GPT-SoVITS itself |

The audio belongs to Valve and its voice actors. Keep it, and anything trained
from it, local.

## Adding a word the voice mispronounces

Add a line to `src/deadlock_voice/pronunciations.rep` (ARPAbet, same notation
as CMUdict) and restart `dlv-chat`. If the word appears in the hero's own
lines, retrain as well so the model learns it against the right phonemes.

Two scripts help, both run with `tools/gsv-venv/bin/python`:

- `scripts/gsv_g2p.py words.txt` prints the phonemes the front end produces
  for each word it has to guess at.
- `scripts/gsv_phones.py venator` prints what a phoneme recogniser hears in
  the game's recordings of that word, so a name is spelled the way the actors
  say it ("OSIC" turned out to be said letter by letter).

The file is shared by all heroes.

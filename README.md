# Deadlock character voice mod

Type a chat message, hear it in your hero's voice. Rat King first.

It runs outside the game for now: a local web page where you pick a hero and
type. Hooking it to in-game chat is a later step. Background, model choice and
open questions are in [docs/research.md](docs/research.md).

## How a message becomes audio

1. Chat shorthand is expanded ("gg" → "good game") and spelling is corrected
   by a checker that knows the game's vocabulary ("crumbun" → "crumbum").
2. If the result is a line the hero already says in the game, the original
   recording is played.
3. Otherwise a GPT-SoVITS model fine-tuned on the hero's voice lines
   synthesises it, imitating a reference clip. Messages containing a
   game-only word ("crumbum") use a clip where the hero says that word.

## Setup

Needs `uv`, `ffmpeg`, `git`, Deadlock installed through Steam, and an AMD GPU
with working ROCm support in the kernel driver (developed on an RX 7900 XTX).
An NVIDIA card would need a different PyTorch build in the setup script.

```sh
uv sync
uv run dlv-extract --hero ratking     # voice lines + subtitles out of the game, ~10 s
scripts/setup_gptsovits.sh            # GPT-SoVITS + PyTorch ROCm + base models, ~16 GB
uv run dlv-train --hero ratking       # fine-tune, roughly 45 minutes
uv run dlv-chat                       # then open http://127.0.0.1:8765
```

`dlv-chat` works before training too; it then uses the untrained base model
(the page says so), which copies the timbre of a reference clip but not the
accent.

## What goes where

| Path | Contents |
|---|---|
| `src/deadlock_voice/extract.py` | Game files → `data/dataset/<hero>/` (wavs, `manifest.jsonl`, `lexicon.json`) |
| `src/deadlock_voice/gsv.py` | Drives GPT-SoVITS: dataset prep, training, its HTTP server |
| `src/deadlock_voice/text.py` | Shorthand table and game-aware spell checker |
| `src/deadlock_voice/voice.py` | The replay / reference-pick / synthesise pipeline; hero list |
| `src/deadlock_voice/server.py`, `web/` | The chat page and `POST /api/speak` |
| `src/deadlock_voice/pronunciations.rep` | Phoneme overrides for words the TTS front end gets wrong |
| `eval/chat_lines.txt`, `scripts/gsv_synth.py` | Fixed test sentences and a batch synthesiser for comparing models |
| `data/`, `models/`, `tools/` | Git-ignored: extracted audio, trained weights, GPT-SoVITS itself |

The audio belongs to Valve and its voice actors. Keep it, and anything trained
from it, local.

## Adding a word the voice mispronounces

Add a line to `src/deadlock_voice/pronunciations.rep` (ARPAbet, same notation
as CMUdict) and restart `dlv-chat`. If the word appears in the hero's own
lines, retrain as well so the model learns it against the right phonemes.

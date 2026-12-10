# Research notes

Written 2026-12-09. Goal: type in Deadlock chat, hear it in your hero's voice.
Rat King first.

## 1. Mining voice lines from the game — solved

Everything needed is in the install, and the pairing is exact.

| What | Where |
|---|---|
| Subtitles | `game/citadel/resource/localization/citadel_generated_vo/citadel_generated_vo_english.txt` — loose text file, `"key" "text"` |
| Audio | `sounds/vo/<hero>/**.vsnd_c` inside `game/citadel/pak01_dir.vpk` |
| Decoder | [Source 2 Viewer CLI](https://s2v.app/ValveResourceFormat/guides/command-line.html) 21.2, native Linux binary |

A subtitle key is the audio file's name plus a mixer suffix:
`ratking_be_careful_01_hero_3d` → `ratking_be_careful_01.vsnd_c`. Longest-prefix
matching pairs every one of Rat King's 1674 subtitle keys with a file.

`uv run dlv-extract --hero ratking` does the whole thing in about 10 seconds:

| | |
|---|---|
| Clips with transcript | 1658 |
| Total audio | 59.0 min (44.1 kHz mono, decoded from 128 kbps MP3) |
| Clip length | median 1.7 s, 90% under 3.6 s, longest 14.3 s |
| Distinct words | 1299 |
| "crumbum" / "crumbums" | 31 / 7 clips |
| Skipped | 88 unsubtitled files (grunts, emotes), 1 stage direction (`<BATTLE CRY>`) |

Two things about the data to keep in mind:

- **39% of the audio is pings** ("Careful, Billy.", "Paige's missing.") — 22.7
  of the 59 minutes. They are clean and cover every hero and item name, but
  they are flat and repetitive. The other 36 minutes (kills, abilities,
  match-start conversations) carry the character. Training may need to
  down-weight pings; that is an experiment, not a known.
- **The source is MP3.** Fine for the v2-family and LLM-based models below;
  GPT-SoVITS's own notes say its v3/v4 models do poorly on average-quality
  training audio.

Every hero uses the same layout (about 1500–2000 lines each), so
`--hero <codename>` should work for the rest. Codenames differ from display
names (`punkgoat` = Billy, `atlas` = Abrams); the map is in
`localization/citadel_gc_hero_names/`.

## 2. Model options

There is no published head-to-head of these models on accent fidelity for a
fine-tuned character voice. The ranking below comes from each model's design,
its documentation, and practitioner write-ups. A bake-off on our own data
(section 4) is what actually decides.

### What the requirements imply

| Requirement | What it needs from the model |
|---|---|
| Accent and tone hold on any input | **Fine-tuning**, not zero-shot cloning. Zero-shot copies timbre from a few seconds of audio but tends to drift toward a neutral accent on text unlike the reference. An hour of data is plenty for every fine-tunable model here. |
| "crumbum" sounds like the game | Handled mostly outside the model, in layers — see section 3. The model helps if it takes a **phoneme dictionary** and a **reference clip** at inference. |
| Trains on an RX 7900 XTX | 24 GB is enough for all of them. The real risk is CUDA-only dependencies (flash-attention, bitsandbytes, custom CUDA ops), not memory. |
| Chat-speed response | Sub-second synthesis for a one-line message. |
| Expand to ~40 heroes | Short training runs, small per-hero weights. |

### Candidates

| Model | License | Fine-tuning | Phoneme control | Reference clip at inference | Notes |
|---|---|---|---|---|---|
| **GPT-SoVITS** v2ProPlus ([bilibili/GPT-SoVITS](https://github.com/bilibili/GPT-SoVITS)) | MIT | First-class. Built for 1 min – 1 h of data; minutes to train. | Yes — ARPAbet override file (`engdict-hot.rep`) | Yes | `install.sh --device ROCM` exists. HTTP API included (`api_v2.py`). Per-hero weights are a few hundred MB. English is not its strongest language. |
| **VoxCPM** 1.5 / 2 ([OpenBMB/VoxCPM](https://github.com/OpenBMB/VoxCPM)) | Apache-2.0 | Official LoRA and full fine-tune | No | Optional | One tester reports strong retention of a non-American English accent after LoRA. 44.1 kHz output. Full fine-tune of v2 is tight on 24 GB. |
| **Qwen3-TTS** 0.6B / 1.7B ([QwenLM/Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS)) | Apache-2.0 | Official single-speaker scripts | No | Optional | Default learning rate is reported too high for small datasets; needs care. |
| **Orpheus** 3B ([canopyai/Orpheus-TTS](https://github.com/canopyai/Orpheus-TTS)) | Apache-2.0 | LoRA, 50–300+ examples | No | No (voice is baked in) | English-native and expressive. Slowest of the group. Common recipes lean on Unsloth/bitsandbytes, which are awkward on ROCm. Repo quiet since Dec 2025. |
| **Chatterbox** ([resemble-ai/chatterbox](https://github.com/resemble-ai/chatterbox)) | MIT | Community toolkits only, early | No | Yes | Best used as the zero-shot baseline: no training, good English, an emotion-intensity knob. |
| **F5-TTS** ([SWivid/F5-TTS](https://github.com/SWivid/F5-TTS)) | MIT code; pretrained weights CC-BY-NC | Official | No | Yes (required) | Fine for a personal mod; the weight license matters only if models get shared. |

Considered and set aside: IndexTTS2 (official repo is inference-only, custom
license), Fish Speech / CosyVoice 3 (viable LoRA, no advantage here), XTTS-v2
and StyleTTS2 (older, harder to train), Kokoro and Piper (no voice cloning),
RVC (voice *conversion*: it fixes timbre but the accent comes from whatever
TTS feeds it).

### Recommendation

**Start with GPT-SoVITS v2ProPlus; run VoxCPM LoRA as the challenger; use
Chatterbox zero-shot as the no-training baseline.**

Why GPT-SoVITS first:

- It is the only candidate with an explicit phoneme front end, so a word's
  pronunciation can be pinned exactly rather than hoped for.
- It always synthesises against a reference clip. We have 1658 of them, so we
  can pick one that contains the same rare word or the same mood as the chat
  message.
- Its v2 family tolerates average-quality training audio (ours is MP3).
- It trains in minutes and the weights are small, which matters at 40 heroes.
- It has a ROCm install path. Its installer pins ROCm 6.2 wheels and looks
  for `/opt/rocm`; we would install the ROCm 7.2 PyTorch wheel by hand instead.

PyTorch itself is confirmed on this machine: `scripts/gpu_smoke.py` trained a
small conv + transformer model on the 7900 XTX with `torch 2.14.1+rocm7.2`
(fp32 248 ms/step, fp16 autocast 67 ms/step, no system ROCm install needed).
That proves the base stack, not GPT-SoVITS's own dependencies.

Its known weakness is English prosody, which is why an English-strong
challenger runs alongside. If GPT-SoVITS sounds stiff on Rat King, VoxCPM or
Qwen3-TTS takes over and the "crumbum" problem leans harder on the layers in
section 3.

Use v2ProPlus rather than the newer V5: V5's headline speed-ups (`cuda_graph`,
`flash_attention`) are CUDA features, and v2ProPlus is the version the project
recommends for imperfect data.

**Naming hazard:** the project moved to `bilibili/GPT-SoVITS`.
`RVC-Boss/GPT-SoVITS` is now a fork created 2026-11-23. Clone from bilibili.

## 3. Making known words sound right

No single trick does this. Stack them, cheapest and most faithful first:

1. **Whole-line replay.** If the message (after autocorrect) matches an
   existing line, play the real clip. "Careful, Billy" is then the actual
   recording. 1566 distinct lines are available.
2. **Fine-tuning exposure.** "crumbum" appears in 31 training clips, so a
   fine-tuned model has heard it many times in context.
3. **Pronunciation dictionary.** Pin `CRUMBUM` → `K R AH1 M B AH2 M` and
   similar for slang and hero names. GPT-SoVITS only.
4. **Reference retrieval.** `lexicon.json` maps every word to the clips that
   contain it. For a message with "crumbum", use one of those 31 clips as the
   reference so the model is conditioned on the real delivery.
5. *(Stretch)* **Splicing** the real word audio into synthesised speech via
   forced alignment. Likely to leave audible seams; only worth trying if 1–4
   fall short.

### Autocorrect

It has to protect game vocabulary, or it will "fix" crumbum into "crumb um".
Plan: [SymSpell](https://github.com/mammothb/symspellpy) with a dictionary of
general English plus the hero's lexicon plus hero and item names from the
localization files. That also pulls near-misses toward known words
("crumbun" → "crumbum"), which feeds layers 1, 3 and 4. Chat shorthand ("gg",
"mia", "ty") needs an explicit expansion table ahead of the spell checker.

### Runtime pipeline

```
chat text
  → expand shorthand → autocorrect (game-aware)
  → matches an existing line?  yes → play the original clip
                               no  → pick reference clip (shared rare words, mood)
                                   → fine-tuned TTS + pronunciation dictionary
  → audio out
```

## 4. Bake-off plan

1. Hold out about 40 clips that never enter training.
2. Day one, no training: Chatterbox, VoxCPM and GPT-SoVITS zero-shot on 20
   chat-style test sentences ("crumbum" lines, hero names, slang, shouting).
3. Fine-tune GPT-SoVITS v2ProPlus and a VoxCPM LoRA on the rest.
4. Score by ear first. Back it with speaker-embedding similarity against the
   held-out clips and Whisper word error rate for intelligibility.

## 5. Languages

| Part | Realistic choices | Pick |
|---|---|---|
| Training and inference | Python only — every candidate is PyTorch | Python |
| Game-file mining | Python driving the S2V CLI, or C# using the ValveResourceFormat library directly | Python (done, about 150 lines) |
| Test chat window | Python: terminal REPL, Gradio, or FastAPI plus one HTML page | FastAPI + small page, with a REPL for free |
| Game-side companion (later) | Anything that can make an HTTP call: Python, Rust, C# | Decide when we get there |

**Python for the whole first phase**, shaped as a local service
(`POST /speak {hero, text}` → audio). The service boundary is the point: the
piece that eventually talks to the game can be written in whatever suits that
job, and the model can be swapped without touching it.

Rust or C# becomes worth it only for shipping to other people without a
Python install. That would mean exporting the model to ONNX and running it
with ONNX Runtime. It is feasible later and wasted effort before the voice
sounds right.

Python 3.12 via `uv`: the system Python is 3.14, which most ML packages do not
support yet.

## 6. GPT-SoVITS on the RX 7900 XTX: what it took

GPT-SoVITS was chosen on 2026-12-09. It runs on this card, with four
adjustments, all encoded in `scripts/setup_gptsovits.sh` and
`src/deadlock_voice/gsv.py`:

| Problem | Fix |
|---|---|
| `torchaudio` 2.9+ hands audio decoding to `torchcodec`, which has no ROCm build | Pin torch and torchaudio 2.8.0 from the ROCm 6.4 index |
| Half-precision convolutions segfault inside MIOpen (AMD's cuDNN) | Run everything with conv layers in fp32. Only the GPT half, a pure transformer, uses 16-bit autocast |
| MIOpen benchmarks conv algorithms for every new input length: about 10 s per utterance of a not-yet-seen length | `MIOPEN_FIND_MODE=FAST` → about 1 s per chat line after a one-time warm-up |
| Upstream `requirements.txt` omits `resampy` and lets the resolver pick a broken gradio 3 | Add `resampy`, pin `gradio>=4.44,<5` |

Upstream's `install.sh --device ROCM` was not used: it wants conda and a
system ROCm in `/opt/rocm`. The PyTorch wheel bundles its own ROCm runtime.

### The front end mangled "crumbum"

GPT-SoVITS converts English to phonemes with CMUdict. For unknown words it
splits them into dictionary pieces, spells out pieces of three letters or
fewer, and otherwise guesses. On Rat King's vocabulary:

| Word | Clips | Default phonemes | Reads as |
|---|---|---|---|
| crumbum | 31 | `K R AH1 M AH1 M` | "crum-um" |
| crumbums | 7 | `K R AH1 M Y UW1 EH1 M EH1 S` | "crum U M S" |
| ult | 43 | `Y UW1 EH1 L T IY1` | "U L T" |
| fam | 1 | `EH1 F EY1 EH1 M` | "F A M" |
| undead | 1 | `AH0 N D IY1 D` | "un-deed" |

77 of his 1299 words are outside the dictionary and about 25 came out wrong.
Training on those would have taught the model the wrong sound for each
phoneme sequence, so `src/deadlock_voice/pronunciations.rep` overrides them
and is installed before both training and synthesis. Each new hero needs the
same check of their out-of-dictionary words.

A few hero names were left on the front end's guess because the right answer
needs a listen: Venator (`V EH1 N AH0 T ER0`), Infernus, Vyper.

### First fine-tune: Rat King, 2026-12-09

Defaults from upstream's web UI: SoVITS 8 epochs (about 29 min, 14.8 GiB VRAM,
fp32, batch 12), GPT 15 epochs (about 6 min). Train them one after the other:
together they exceed 24 GiB and the SoVITS run dies with out-of-memory.
Synthesis takes 0.6–1.2 s per chat line.

Nobody has listened to the result yet. Machine scores on the 12 lines in
`eval/chat_lines.txt`, same reference clip for both models
(`scripts/gsv_eval.py`):

| | Speaker similarity | Word error rate |
|---|---|---|
| Real Rat King, held-out clips (ceiling) | 0.827 | |
| A different hero, Abrams (floor) | 0.565 | |
| Base model, zero-shot | 0.730 | 10% |
| Fine-tuned | 0.776 | 14% |

Fine-tuning closed about half the gap between zero-shot and the real voice.
The similarity model is the one GPT-SoVITS itself conditions on, so this is a
relative comparison, not proof. Word error rate is from Whisper `small.en` and
is hard to read here: a stronger accent and a word like "crumbum" both raise
it without the speech being worse. Two fine-tuned lines to check by ear,
because the recogniser stumbled on them: line 5 ("...ya crumbum." heard as
"ya crump", possibly a clipped ending) and line 9 ("Careful" heard as
"Capitol").

The samples are in `data/samples/ratking/{zero-shot,fine-tuned}/NN.wav`,
numbered by line.

## 7. Delivery: pauses, exclamations, intensity (2026-12-09)

Goal: typing `,` `.` `!` should produce what it says. Everything here was
judged by measurement (`dlv-eval`), because the first round was done with
nobody listening. Treat the numbers as "does it respond to punctuation", not
"does it sound good".

### What was wrong

- **Multi-sentence messages broke.** "You suck. You're the worst. I hate you."
  came out with sentences dropped or crammed in 3 takes of 4. Rat King's clips
  are nearly all single sentences, so the model treats the first full stop as
  the end.
- **"!" did nothing.** With one fixed reference clip, exclaimed lines were no
  more forceful than plain ones.
- **Subtitle punctuation does not describe delivery.** Measured on the real
  clips: words with nothing between them sit 0.08 s apart and a full stop is a
  0.56 s pause, but 102 commas had no pause at all, 135 unmarked spots had a
  real pause, and "!" only loosely tracked forcefulness (AUC 0.69).
- **The front end only understands `,` `.` `!` `?`.** It spells capitalised
  words letter by letter ("DEAD!" → "D E A D"), deletes "…", and reads " - "
  as "minus". 443 training lines had no end punctuation.

### What was done

1. **One punctuation dialect** (`dataset.speakable`), applied to training text
   and chat text alike: capitals lowered and turned into "!", "…" and dashes
   mapped to marks the front end knows, every line ends in a mark.
2. **Transcripts relabelled from the audio** (`prosody.py`,
   `scripts/gsv_prosody.py`). Every clip is force-aligned (torchaudio MMS_FA)
   and measured for pitch and spectral tilt. Commas go where he pauses
   0.25–0.45 s, full stops where he pauses longer, commas he talks through are
   removed, and "!" marks lines whose arousal z-score is above +0.5. 545 of
   1658 transcripts changed. The GPT half was retrained on these (6 minutes);
   the SoVITS half was not.
3. **Each sentence synthesised separately**, joined with 0.22 s of silence,
   which lands on his real 0.56 s sentence pause.
4. **Reference clip chosen per sentence by intensity**: ordinary, `!`, and
   `!!` or ALL CAPS. The reference drives energy far more than the text does.
   Output comes out calmer than its reference, so each clip sits above the
   level it should produce.

### Result

`eval/prosody_lines.txt`, 4 random seeds per line:

| | First fine-tune, one reference, whole message | Now |
|---|---|---|
| Glitched takes | 7 of 72 | 3 of 84 (real clips trip the detector 1.5% of the time) |
| Full stops with no pause | 3 of 8 that survived | 0 of 20 |
| Silence at a full stop | 0.48 s | 0.62 s (real 0.56 s) |
| Silence at a comma | 0.52 s | 0.22 s (real short pause 0.12–0.25 s) |
| Arousal, plain line | −1.10 | −0.71 (real median −0.46) |
| Arousal, `!` | no different from plain with one reference | +1.11 (real median +0.85, 90th percentile +1.38) |
| Arousal, `!!` / CAPS | — | +2.05 |
| `!` more forceful than the same words with `.` | 3 of 4 | 19 of 19 |

A measurement mistake worth remembering: `scripts/gsv_synth.py` was first
given relative weight paths, and GPT-SoVITS silently substituted its base
model, so one whole comparison measured the wrong model. The script now
refuses weights it cannot find.

### Not done

- Question intonation ("?") is untested.
- Plain lines still come out a little flatter than his median.
- Quiet menace ("I'll remember the tip when I'm gnawing on your bones") has
  no way to be asked for; there are only three levels, all on one axis.
- The SoVITS half still has the old transcripts. Retraining it (about 30
  minutes) would make it consistent with the new labels.

## 8. Open questions

- **Getting chat text out of the game, and audio back in.** Not researched in
  depth. Existing Deadlock mods (chat translators) use an external companion
  process rather than code inside the game. The likely shape is a companion
  that reads chat and either plays audio locally or feeds a virtual microphone
  so teammates hear it through voice chat. What is permitted needs checking
  before any of it is built.
- **Do pings help or hurt** the character's delivery when included in training?
  The first fine-tune included them all.
- **Epoch counts are upstream defaults**, not tuned. GPT checkpoints at 5, 10
  and 15 epochs are kept in `tools/GPT-SoVITS/GPT_weights_v2ProPlus/` for
  comparison if 15 sounds overcooked.
- **Voice actors and Valve own this material.** Extracted audio and trained
  weights stay local (`data/`, `models/` are git-ignored) and are not for
  redistribution.

## Sources

- [Source 2 Viewer — exporting sounds](https://s2v.app/ValveResourceFormat/guides/exporting-sounds.html), [command line](https://s2v.app/ValveResourceFormat/guides/command-line.html)
- [Deadlock wiki — transcription style guide](https://deadlock.wiki/Deadlock:Style_guide/Transcription) (location of caption files)
- [bilibili/GPT-SoVITS README](https://github.com/bilibili/GPT-SoVITS) (version notes, install options)
- [Instavar — Which TTS model should you use? (2026)](https://instavar.com/research/tts/choose-a-tts-model) (fine-tuning experience across models, one tester, one voice)
- [Baseten — Fine-tuning Qwen3-TTS](https://www.baseten.co/blog/fine-tuning-qwen3-tts-for-high-quality-voice-cloning/)
- [gokhaneraslan/chatterbox-finetuning](https://github.com/gokhaneraslan/chatterbox-finetuning)
- [PyTorch ROCm wheel index](https://download.pytorch.org/whl/rocm7.2)

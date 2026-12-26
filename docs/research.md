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
adjustments, all encoded in `src/deadlock_voice/engine.py` and
`src/deadlock_voice/gsv.py`:

| Problem | Fix |
|---|---|
| `torchaudio` 2.9+ hands audio decoding to `torchcodec`, which has no ROCm build | At first torch and torchaudio 2.8.0 from the ROCm 6.4 index; since 2026-12-16 a newer version with our own loading of wav files ([section 14](#14-pytorch-215-on-every-system-2026-12-16)) |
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
phoneme sequence, so `src/deadlock_voice/config/pronunciations.rep` overrides them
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
a fixed text file (since removed), same reference clip for both models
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

The test lines (now `lines` in `config/evaluation.yaml`), 4 random seeds per line:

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

A measurement mistake worth remembering: a batch synthesis script (since
removed) was first given relative weight paths, and GPT-SoVITS silently
substituted its base model, so one whole comparison measured the wrong model.

### Not done

- Question intonation ("?") is untested. (Measured since: section 8,
  "Questions".)
- Plain lines still come out a little flatter than his median.
- Quiet menace ("I'll remember the tip when I'm gnawing on your bones") has
  no way to be asked for; there are only three levels, all on one axis.
- The SoVITS half still has the old transcripts. Retraining it (about 30
  minutes) would make it consistent with the new labels.

## 8. More heroes (2026-12-09 to 12-11)

Nine more heroes were trained the way Rat King was (section 7), unattended,
with one page each in [docs/heroes/](heroes/README.md). Doing it nine times
showed where the method had been fitted to one voice.

### What had to change

1. **A comma has to be a pause the hero really makes.** The first rule kept a
   written comma if the hero paused 0.08 s there. Vyper talks through her
   commas, so her model learned that a comma means nothing: 0.07 s, 16 of 26
   under a tenth of a second. The rule is now 0.15 s (`SPOKEN_THROUGH`), and
   her commas came out at 0.18 s with 6 of 28 missed. A threshold fitted to
   each hero was tried first and was worse: it turned the closure before a
   "t" or "k" into commas.
2. **Growled lines have no pitch.** Arousal was the mean of pitch and
   spectral tilt, and a clip with no measurable pitch got no score. For
   Drifter, Deadman Danny and Rat King that was 7-8% of clips, and exactly
   the loudest ones. They are now scored on tilt alone.
3. **Loud lines are short.** GPT-SoVITS needs a reference of three seconds or
   more, and most heroes never shout that long. A reference can now be
   several clips played back to back (`heroes.yaml` takes a list).
4. **Each hero has their own pause.** Synthesised sentences are trimmed of
   their own leading and trailing quiet and joined with a per-hero silence,
   set so the gap at a full stop matches the hero's real one: 0.05 s inserted
   for Deadman Danny (whose full stop is 0.22 s), 0.52 s for Drifter (0.78 s).
5. **References are auditioned, not guessed** (`dlv-eval --audition`). For
   each of the three levels it synthesises ten takes with each candidate
   clip and scores how far the result is from the hero's real level, pace
   and commas, how often it glitches, and how much it still sounds like the
   hero (speaker similarity). Loud references tend to buy their loudness by
   drifting off the voice, so similarity is part of the score. The pick is
   then read against the wiki's description of the character, and changed
   where a clip that scores nearly as well is more like them.
6. **Only a hero's own words switch the reference.** A message containing a
   word from the hero's vocabulary used to switch to a clip with that word in
   it. "Vocabulary" included contractions ("ain't", "you're") and names the
   whole cast says, so most messages ignored the tuned references. Now only
   words at most two heroes say count ("crumbum", "pruno").
7. **Chat spellings.** "noooo" was read as "no, oh, oh, oh"; stretched
   letters are cut back to the commonest real word. Laughs ("hahaha", "lol")
   are recognised as laughs. Stage directions in subtitles (`<laughs>`,
   `*sigh*`) are no longer spoken, and clips that are only a sound are kept
   apart (`sounds.jsonl`). Vocabulary the whole game shares, hero names and
   item names included, is protected from autocorrect for every hero
   (`data/game_terms.json`).
8. **Pronunciations were checked against the recordings**, not by reading
   phonemes: a phoneme recogniser (`scripts/gsv_phones.py`) was run on the
   clips that contain each out-of-dictionary word. About 100 entries were
   added to `pronunciations.rep`.
9. **A recorded laugh.** The Doorman answers Vyper with seven seconds of
   laughter. A hero can name such a clip (`laugh` in `heroes.yaml`); it is
   played, untouched, wherever a message laughs, with the words around it
   spoken as usual.
10. **Some lines are recorded with an effect.** The speeches of The Doorman's
    ultimate echo for about a second; nothing else of his does. Used as a
    reference such a clip garbled up to seven takes in ten, so a hero can
    mark them (`effect_clips`) and they are never imitated. They stayed in
    his training data, and his synthesised speech was measured to be as dry
    as his dry recordings. Found by measuring how long each clip takes to
    die away after its last word, per group of lines.
11. **A voice that always echoes.** Every line of Rem's rings for about a
    second. The model learns the echo, which is right, but joining
    sentences with silence between them is wrong for him: in his recordings
    the next sentence starts while the last is still dying away. Heroes
    marked `echo` have their pause counted from where the speech stops,
    with the next sentence mixed in over the tail (docs/heroes/familiar.md).
12. **A swallowed comma can be caught and retried.** Heroes who talk
    through commas lose typed ones at random: the same sentence pauses with
    one seed and not with the next. There is no stronger mark to type (the
    front end collapses repeated commas). With `comma_retries` a sentence
    that comes out with fewer pauses than it has commas is synthesised
    again, and the take with the most pauses is kept. Pauses are counted
    from the audio (`voice.count_pauses`), which agrees with forced
    alignment about three times in four. See the table below; it is on only
    where it clearly helped. (Since section 10 the extra takes are made
    together with the first, not one after another as needed.)
13. **Short words in capitals.** "I said NO" was spoken "N, O": any capital
    word under four letters was taken for an initialism. Common short words
    are now said as words, and an initialism next to another capital ("the
    OSIC, I ...") is no longer lowered along with it. Found because Mina's
    "Die, die, DIE!" had been labelled D, I, E; seven lines across the cast
    were affected, and only hers, a reference clip, was retrained for.

### The night the desktop died

The first unattended run stopped at the fourth hero. The Doorman's SoVITS
fine-tune at batch 12 filled the 24 GiB card, which also draws the desktop.
The compositor aborted, the laptop (lid closed, on a dock) went to sleep, and
the external GPU did not come back on wake. Since then:

- a training process may use at most 75% of the card (`scripts/gsv_site/`),
  so it fails on its own instead of starving the desktop;
- `gsv.py` watches free memory and stops the job when under 2 GiB is left;
- SoVITS trains at batch 8 (about 12 GiB, 30-35 minutes a hero);
- long jobs run under `systemd-inhibit`, including the lid switch;
- jobs run one at a time (since 2026-12-15 with `dlv-add-hero`).

The Doorman was the one to break it because he has what nobody else has:
the speeches of his ultimate, 94 clips and a quarter of his audio, ten of
them 20 to 59 seconds long. Nobody else has a clip over 21 seconds. Memory
in both trainers follows the longest clips in a batch. His GPT half would
not fit at batch 12 either and was trained at 6.

### Results

`dlv-eval`, 84 takes of 21 sentences per hero, with comma retries where
they are on (see below). In brackets, the same thing measured on the
hero's real recordings. Arousal is in standard deviations
from the hero's own average line.

| Hero | Full stop | Comma | Commas missed | "." | "!" | "!!" | "!" louder | Glitched | Similarity (real / other hero) | Words wrong |
|---|---|---|---|---|---|---|---|---|---|---|
| Rat King | 0.60 s (0.59) | 0.24 s (0.12) | 1 of 22 | -0.63 (-0.30) | +1.15 (+0.72) | +2.04 | 24 of 24 | 3 | 0.803 (0.827 / 0.574) | 12% |
| Vyper | 0.31 s (0.32) | 0.21 s (0.08) | 4 of 28 | -0.60 (-0.53) | +0.92 (+0.98) | +1.61 | 24 of 24 | 1 | 0.746 (0.799 / 0.596) | 11% |
| Drifter | 0.80 s (0.78) | 0.19 s (0.08) | 10 of 28 | -0.21 (-0.30) | +0.82 (+0.72) | +1.03 | 24 of 24 | 0 | 0.744 (0.802 / 0.612) | 10% |
| Deadman Danny | 0.24 s (0.22) | 0.24 s (0.06) | 4 of 28 | -0.16 (-0.33) | +0.64 (+0.73) | +1.06 | 22 of 24 | 0 | 0.804 (0.863 / 0.545) | 1% |
| The Doorman | 0.56 s (0.56) | 0.18 s (0.14) | 4 of 28 | -0.53 (-0.36) | +0.77 (+0.76) | +1.02 | 24 of 24 | 0 | 0.779 (0.825 / 0.589) | 9% |
| Venator | 0.69 s (0.69) | 0.32 s (0.06) | 4 of 28 | -0.58 (-0.26) | +1.01 (+0.80) | +1.92 | 23 of 24 | 1 | 0.749 (0.777 / 0.635) | 4% |
| Viscous | 0.70 s (0.70) | 0.17 s (0.12) | 3 of 28 | -0.29 (-0.31) | +0.98 (+0.75) | +1.39 | 24 of 24 | 0 | 0.758 (0.816 / 0.480) | 4% |
| Rem | 0.44 s (0.44) | 0.30 s (0.08) | 4 of 28 | -0.44 (-0.33) | +0.83 (+0.71) | +1.57 | 24 of 24 | 0 | 0.715 (0.810 / 0.424) | 10% |
| Lady Geist | 0.72 s (0.72) | 0.23 s (0.08) | 4 of 28 | -0.29 (-0.39) | +0.86 (+1.00) | +1.20 | 24 of 24 | 0 | 0.758 (0.842 / 0.622) | 2% |
| Dynamo | 0.56 s (0.56) | 0.22 s (0.06) | 7 of 28 | -0.17 (-0.29) | +1.47 (+1.09) | +1.79 | 24 of 24 | 0 | 0.722 (0.787 / 0.583) | 8% |
| Vindicta | 0.75 s (0.74) | 0.33 s (0.06) | 5 of 28 | -0.66 (-0.49) | +0.62 (+0.79) | +0.93 | 24 of 24 | 0 | 0.714 (0.812 / 0.460) | 4% |
| Haze | 0.58 s (0.58) | 0.25 s (0.12) | 0 of 28 | -0.04 (-0.21) | +1.07 (+1.04) | +1.85 | 22 of 24 | 0 | 0.760 (0.862 / 0.479) | 6% |
| Mina | 0.43 s (0.44) | 0.24 s (0.08) | 3 of 28 | -0.23 (-0.43) | +0.76 (+0.99) | +1.25 | 23 of 24 | 1 | 0.733 (0.780 / 0.532) | 13% |
| Wraith | 0.52 s (0.52) | 0.24 s (0.06) | 7 of 28 | -0.56 (-0.38) | +1.01 (+0.78) | +1.78 | 24 of 24 | 0 | 0.764 (0.805 / 0.527) | 5% |
| Lash | 0.66 s (0.66) | 0.36 s (0.12) | 1 of 28 | -0.10 (-0.25) | +0.98 (+0.74) | +1.30 | 24 of 24 | 0 | 0.767 (0.812 / 0.665) | 4% |

Rat King was not retrained; his row is the model from section 7 measured
again with the changes above that apply at synthesis time.

### Comma retries, hero by hero

Typed commas that came out under 0.1 s, of 28 (22 for Rat King), without
and with two retries, and how many times a sentence with a comma was
synthesised on average with retries on:

| Hero | Without | With | Syntheses | On? |
|---|---|---|---|---|
| Rat King | 1 | 1 | 1.3 | no |
| Vyper | 6 | 4 | 2.0 | yes |
| Drifter | 10 | 11 | | no |
| Deadman Danny | 4 | 4 | 1.8 | no |
| The Doorman | 6 | 4 | 2.4 | yes |
| Venator | 6 | 4 | 2.2 | yes |
| Viscous | 6 | 3 | 1.9 | yes |
| Rem | 4 | 4 | 1.9 | no |
| Lady Geist | 7 | 4 | 2.1 | yes |
| Dynamo | 14 | 7 | 2.3 | yes |
| Vindicta | 10 | 5 | 2.2 | yes |
| Haze | 4 | 0 | 1.8 | yes |
| Mina | 5 | 3 | 1.4 | yes |
| Wraith | 10 | 7 | 2.4 | yes |
| Lash | 3 | 1 | 1.4 | yes |

Retries roughly double the time a sentence with a comma takes (a sentence
without one is unaffected). That was with the takes made one after another;
made together, as they are since section 10, three cost about 40% more than
one. They are on wherever they removed two or more
misses, and off for the four heroes they did nothing for; it is one line
per hero in `heroes.yaml` either way. Most of what is left for everyone is
the list "Billy, Haze, Abrams,": three names in a row are said as one
phrase however many times the model is asked.

### Questions

Whether a typed "?" changes how a sentence ends had not been measured
(section 7). Six sentences were synthesised ending in "." and in "?", three
seeds each, for the first ten heroes, and the pitch of the last fifth of
each take compared with the rest of it.

| Hero | "." ends higher | "?" ends higher | Median change at the end, "." then "?" |
|---|---|---|---|
| Rat King | 0 of 16 | 6 of 16 | -12.9, -1.8 semitones |
| Vyper | 0 of 18 | 9 of 18 | -5.7, +1.1 |
| Drifter | 0 of 18 | 4 of 18 | -9.5, -6.7 |
| Deadman Danny | 5 of 18 | 10 of 18 | -3.9, +2.9 |
| The Doorman | 2 of 18 | 5 of 18 | -4.0, -2.5 |
| Venator | 3 of 17 | 13 of 18 | -1.7, +4.6 |
| Viscous | 1 of 18 | 9 of 18 | -8.4, +1.1 |
| Rem | 0 of 17 | 8 of 18 | -15.1, -5.9 |
| Lady Geist | 0 of 18 | 2 of 18 | -5.5, -3.8 |
| Dynamo | 0 of 18 | 9 of 16 | -3.6, +2.2 |

A question mark lifts the ending for every hero, and the pitch rises
outright in about four takes in ten. That is close to what the heroes
themselves do: in their recordings, yes/no questions end on a rise 30 to
50% of the time and statements 10 to 20% (Deadman Danny, who ends
everything on the up, 40%). Drifter, The Doorman and Lady Geist respond
least. Nothing was changed on the strength of this.

### Tried and dropped

- **Lower sampling temperature for steadier commas.** Drifter's commas are
  either a clear pause or none. At temperature 0.8 and 0.6 the share that
  vanished went up, not down (10, 13 and 14 of 28).
- **A comma threshold per hero** (above).

## 9. Pace (2026-12-11)

The first complaint from listening was that Vyper was "too quick". Nothing in
`dlv-eval` measured pace, so nothing had caught it; it now reports letters a
second on one-sentence lines, plain and exclaimed, beside the hero's own.

Comparing stored takes with the recordings, by letters a second on plain
one-sentence lines: Vyper's model was 24% over her median, Lash's 20%, Dynamo's
17%, and Drifter's, Deadman Danny's and The Doorman's about 10%. The others are
at or under their hero's pace (Rat King and Venator well under). Only Vyper
has been changed.

What was learned on her (details and the table in
[heroes/viper.md](heroes/viper.md)):

- The rush is in the fine-tuned prosody half. The untrained base model paces
  the same sentences normally with the same reference clip, and no choice of
  reference clip slows the fine-tuned one.
- It grows with training (17.5, 18.4, 19.3 letters a second after 5, 10 and 15
  epochs) and is strongest on sentences of three or four words.
- Training the prosody half on the hero's slower lines only (`train_slowest`
  in `heroes.yaml`) takes off about a tenth. Leaving out pings does the same and
  no more.
- `speed` (GPT-SoVITS's `speed_factor`, which asks the acoustic model for more
  frames per sound) does the rest, and at 0.85 costs nothing measurable in
  speaker similarity or word errors.
- A lower repetition penalty looked like a fix for swallowed commas on one
  run of 14 commas and was not on later ones. Small comma counts are
  noise: the comma test that settled it had 59.

Found on the way: about one take in two hundred starts with a second or more
of noise or a drawn-out vowel before the words (5 of 1,080 stored takes,
across four heroes). The glitch check, which looks for impossibly fast
speech, does not see these, and comma retries could prefer them, since a take
with noise in it has pauses. A take much longer than the sentence could need
is now thrown out and synthesised again.

## 10. Speed (2026-12-11)

Once chat was being spoken in the game, a message took 1.3 to 3.8 s to be
heard. Little of that was the model: a sentence needs about half a second
of it on an idle card. The rest was the work around it, and most of that
is gone. A message is now heard 0.2 to 0.8 s after it appears with the card
idle, and 0.3 to 1.2 s with the game drawing 300 frames a second on the same
card (sentences with commas up to 2 s). The table, the list of changes and
the video memory a full match needs (10.6 GiB for twelve voices) are in
[in-game.md](in-game.md#how-soon-it-is-heard).

What was learned:

- GPT-SoVITS's server reloads weights from disk at every change of speaker
  (0.9 s), and ends every request with a garbage collection and a return of
  video memory (0.27 s). Neither is needed. Both are worked around in
  `scripts/gsv_api.py`, which wraps upstream's server without changing its
  files.
- A batch of three takes of one sentence costs about 40% more than one
  take, not 200%: the prosody half spends its time starting small steps on
  the card, and a step for three rows starts as fast as a step for one (147
  tokens a second for one take, 133 for three).
- For the same reason the processor is no escape: 37 to 44 tokens a second
  on a Ryzen 9 7940HS, at any thread count.
- A third of a loaded voice was dead weight: a part used only in training,
  and a second copy of every weight-normalised convolution. With a 1.2 GiB
  model for Chinese text moved off the card, twelve voices take 10.6 GiB
  where they would have taken 14.
- Takes also fail short. About 1 in 200 takes of long two-comma sentences
  stops after a word or two (2 of 5,900 stored one-sentence takes over all
  heroes). Whole takes are never under 0.42 of the length the hero's own
  pace predicts, the broken ones are at 0.19 and 0.30, and takes under 0.35
  are now thrown out.

## 11. The other thirty voices (2026-12-11 to 12-12)

Every remaining hero was trained the same way, one after another from a
queue: 27 playable heroes, one of them (Sinclair)
as two voices, and Violet and Baba, which the game's files mark as in
development but which have full sets of lines. Yamato was left for last
because most of her lines are in Japanese. Training took 29 to 43 minutes a
voice (11 for each Sinclair, 25 for Yamato), 17 hours of it in all. Each
has a page in [docs/heroes/](heroes/README.md).

### What had to change

1. **Clips are chosen for the character, then measured.** The audition of
   section 8 picks reference clips by measurement alone, and a clip can
   measure well and be the wrong person. Abrams's most energetic clips are
   cheers for his allies, which is not how a hard-boiled detective shouts.
   Nurse Harrow's best-scoring "!" clip was "Perhaps an octopus. Kids love
   cephalopods.", and with it "!" came out no more forceful than ".". So
   before training, a brief was written for each hero from the wiki (who
   they are, their accent, their usual mood, what an exclamation means for
   them), clips that fit it were listed in `data/dataset/<hero>/also.txt`,
   and the audition tried those beside its own. The choice among candidates
   that score well is made by hand, and each hero's page says why.
2. **The audition gives "!!" the clips it gave "!".** For at least eight
   heroes its shouted choice was its forceful one again, and "!!" came out
   level with "!". Each was given a set of its own by hand. The audition's
   scoring has not been fixed.
3. **Pace is checked against the hero.** Plain one-sentence lines should
   fall between the hero's lower quartile and median. Where they did not,
   another clip was tried, and if the model was slow or fast whatever clip
   it imitated, `speed` was set: eleven of the thirty run at a speed other
   than 1, from 0.92 (Seven) to 1.15 (Yamato). The pace a clip shows in the
   audition does not settle it: the full check came out at 0.86 to 1.00 of
   that.
4. **Some subtitles are not what is said.** 532 of Yamato's lines are in
   Japanese and subtitled only "Speaks Japanese", and 35 of Ivy's and
   Bebop's are "Speaks spanish" or "Speaks French". They are left out of
   training. Yamato's 1,216 English lines (28 minutes) were enough.
5. **The recogniser is measured on the real voice too.** Word errors are
   now given beside the same recogniser's errors on 50 of the hero's own
   recordings. It gets 22% of Bebop's real words wrong, so his 12% says
   nothing against the model.
6. **Sinclair is two people**, Henry and Savannah, with under ten minutes
   each, 88% of it pings. They are trained as two voices
   (`other_speakers` in heroes.yaml; a chat message is spoken whole in one of
   them, picked at random). Two things broke on so little audio. Every clip
   held out of their training is under the 1.5 s the speaker comparison
   needs, so it had nothing to compare against; with fewer than five such
   clips it now uses the hero's longest other recordings. And Henry's long
   lines are all at one level, so his "!!" is four of his loudest short
   lines joined, three of them pings: +1.56 where the long lines gave
   +0.74, at a cost in voice match on shouted lines (0.66 against 0.71).
7. **A script must not be edited while the shell is running it.** Abrams's
   job stopped after training because `add_hero.sh` was changed under it;
   bash reads a script as it goes. Follow-up checks are now separate jobs,
   named to sort straight after the hero in training
   (`36-baba.a-artist-final.sh`).
8. **Heat.** On this laptop the processor is at 90 to 92 °C within minutes
   of a training job starting. Ten-minute rests between heroes did not
   lower that; only stopping does.

### Results

`dlv-eval`, 84 takes of 21 sentences per hero, as in section 8; in
brackets, the hero's real recordings. Pace is letters a second on plain
one-sentence lines. The last column is one take of each sentence, 114 words,
so a point is about one word.

| Hero | Pace, plain (real) | Full stop | Comma | "." | "!" | "!!" | "!" louder | Glitched | Similarity (real / other hero) | Words wrong (real) |
|---|---|---|---|---|---|---|---|---|---|---|
| Abrams | 15.0 (15.7) | 0.64 s (0.62) | 0.35 s (0.08) | +0.06 (-0.24) | +1.34 (+0.83) | +1.79 | 23 of 24 | 0 | 0.791 (0.815 / 0.584) | 5% (5%) |
| Grey Talon | 14.7 (16.5) | 0.92 s (0.90) | 0.16 s (0.06) | -0.59 (-0.35) | +0.93 (+0.80) | +1.66 | 24 of 24 | 0 | 0.726 (0.814 / 0.642) | 4% (5%) |
| Seven | 12.3 (13.3) | 0.76 s (0.76) | 0.23 s (0.08) | -0.19 (-0.20) | +1.22 (+0.54) | +1.44 | 23 of 24 | 0 | 0.760 (0.860 / 0.348) | 10% (5%) |
| Bebop | 14.0 (16.4) | 0.60 s (0.62) | 0.24 s (0.06) | -0.51 (-0.26) | +0.90 (+0.78) | +0.82 | 24 of 24 | 0 | 0.770 (0.815 / 0.622) | 12% (22%) |
| McGinnis | 18.3 (18.4) | 0.53 s (0.52) | 0.30 s (0.06) | -0.31 (-0.30) | +0.83 (+0.68) | +1.36 | 24 of 24 | 0 | 0.773 (0.790 / 0.594) | 6% (4%) |
| Paradox | 14.0 (15.7) | 0.68 s (0.68) | 0.29 s (0.06) | -0.65 (-0.49) | +0.74 (+1.00) | +1.10 | 24 of 24 | 0 | 0.775 (0.776 / 0.569) | 7% (8%) |
| Infernus | 18.6 (18.1) | 0.82 s (0.82) | 0.33 s (0.06) | -0.47 (-0.35) | +0.86 (+1.08) | +1.81 | 23 of 24 | 0 | 0.699 (0.764 / 0.599) | 4% (8%) |
| Kelvin | 13.4 (14.6) | 0.67 s (0.68) | 0.34 s (0.06) | -0.19 (-0.37) | +0.96 (+0.86) | +1.69 | 24 of 24 | 0 | 0.797 (0.809 / 0.666) | 6% (7%) |
| Ivy | 13.6 (15.2) | 0.50 s (0.46) | 0.36 s (0.06) | -0.32 (-0.38) | +0.66 (+0.73) | +1.24 | 24 of 24 | 0 | 0.757 (0.787 / 0.518) | 5% (5%) |
| Pocket | 17.4 (18.4) | 0.85 s (0.83) | 0.17 s (0.06) | -0.58 (-0.24) | +0.86 (+0.76) | +2.13 | 24 of 24 | 0 | 0.738 (0.807 / 0.550) | 3% (2%) |
| Holliday | 15.0 (15.6) | 0.64 s (0.64) | 0.30 s (0.08) | -0.58 (-0.50) | +0.90 (+0.81) | +1.19 | 24 of 24 | 0 | 0.772 (0.800 / 0.574) | 5% (5%) |
| Mirage | 14.3 (15.4) | 0.84 s (0.84) | 0.26 s (0.08) | -0.55 (-0.56) | +1.23 (+1.02) | +1.73 | 24 of 24 | 0 | 0.687 (0.748 / 0.680) | 4% (4%) |
| Calico | 17.6 (17.1) | 0.47 s (0.48) | 0.32 s (0.06) | -0.26 (-0.35) | +0.99 (+0.82) | +1.46 | 24 of 24 | 0 | 0.743 (0.766 / 0.555) | 7% (8%) |
| Shiv | 13.8 (15.0) | 0.62 s (0.62) | 0.24 s (0.06) | -0.50 (-0.27) | +1.25 (+0.79) | +2.10 | 24 of 24 | 3 | 0.711 (0.831 / 0.687) | 8% (8%) |
| Warden | 13.8 (15.8) | 0.75 s (0.75) | 0.22 s (0.06) | -0.18 (-0.27) | +0.90 (+0.73) | +1.14 | 22 of 24 | 0 | 0.738 (0.794 / 0.571) | 4% (4%) |
| Mo & Krill | 13.6 (15.2) | 0.62 s (0.62) | 0.44 s (0.08) | -0.11 (-0.30) | +1.01 (+0.85) | +1.63 | 22 of 24 | 0 | 0.780 (0.822 / 0.684) | 1% (4%) |
| Billy | 15.8 (16.9) | 0.48 s (0.48) | 0.28 s (0.08) | -0.36 (-0.34) | +0.99 (+0.87) | +1.60 | 24 of 24 | 0 | 0.800 (0.820 / 0.675) | 3% (9%) |
| Paige | 16.7 (16.8) | 0.44 s (0.44) | 0.26 s (0.10) | -0.29 (-0.45) | +0.95 (+0.87) | +1.62 | 24 of 24 | 0 | 0.739 (0.794 / 0.537) | 6% (5%) |
| Victor | 15.5 (16.1) | 0.60 s (0.60) | 0.13 s (0.06) | -0.81 (-0.23) | +0.70 (+0.77) | +1.52 | 24 of 24 | 0 | 0.740 (0.814 / 0.578) | 5% (5%) |
| Apollo | 14.7 (16.3) | 0.58 s (0.58) | 0.16 s (0.06) | -0.70 (-0.46) | +0.71 (+0.87) | +0.92 | 24 of 24 | 0 | 0.793 (0.831 / 0.601) | 4% (3%) |
| Celeste | 15.0 (16.2) | 0.64 s (0.64) | 0.25 s (0.06) | -0.53 (-0.54) | +1.05 (+0.98) | +2.15 | 24 of 24 | 0 | 0.724 (0.811 / 0.494) | 2% (6%) |
| Graves | 18.1 (18.3) | 0.55 s (0.54) | 0.17 s (0.06) | -0.79 (-0.52) | +0.78 (+1.00) | +1.04 | 24 of 24 | 0 | 0.724 (0.779 / 0.498) | 4% (5%) |
| Silver | 17.5 (18.3) | 0.62 s (0.62) | 0.22 s (0.06) | -0.59 (-0.55) | +0.64 (+0.89) | +1.28 | 24 of 24 | 0 | 0.725 (0.789 / 0.587) | 6% (6%) |
| Solomon | 12.4 (12.5) | 0.73 s (0.72) | 0.14 s (0.14) | -0.34 (-0.27) | +0.86 (+0.77) | +1.50 | 24 of 24 | 0 | 0.754 (0.836 / 0.527) | 9% (10%) |
| Nurse Harrow | 13.6 (15.3) | 0.67 s (0.68) | 0.24 s (0.10) | -0.32 (-0.39) | +0.48 (+0.92) | +0.74 | 22 of 24 | 0 | 0.724 (0.800 / 0.590) | 4% (5%) |
| Violet | 18.2 (18.0) | 0.68 s (0.68) | 0.08 s (0.08) | -0.37 (-0.38) | +0.66 (+0.89) | +1.31 | 24 of 24 | 0 | 0.716 (0.823 / 0.506) | 10% (6%) |
| Baba | 16.0 (15.8) | 0.42 s (0.43) | 0.16 s (0.08) | -0.33 (-0.42) | +0.85 (+0.89) | +1.80 | 24 of 24 | 0 | 0.724 (0.775 / 0.546) | 9% (10%) |
| Sinclair (Henry) | 18.8 (18.9) | 0.53 s (0.52) | 0.26 s (0.10) | -0.53 (-0.54) | +0.69 (+0.72) | +1.56 | 24 of 24 | 0 | 0.743 (0.807 / 0.602) | 7% (3%) |
| Sinclair (Savannah) | 18.0 (17.8) | 0.60 s (0.60) | 0.27 s (0.06) | -0.29 (-0.39) | +0.78 (+0.85) | +1.23 | 24 of 24 | 0 | 0.738 (0.810 / 0.553) | 5% (2%) |
| Yamato | 14.8 (16.1) | 0.56 s (0.59) | 0.20 s (0.06) | -0.32 (-0.34) | +0.74 (+0.66) | +1.47 | 24 of 24 | 3 | 0.749 (0.894 / 0.598) | 9% (10%) |

Reading it:

- Plain lines run from the pace of the hero's slower lines to a few
  percent over the hero's median, as intended, and sentences are spaced as
  the hero's are.
- Commas are held longer than the hero's own for all but Solomon and
  Violet.
- "!!" is not above "!" for Bebop, and is less than 0.3 above it for
  Seven, Holliday, Warden, Apollo, Graves and Nurse Harrow.
- The recogniser gets four or five more words wrong than on the real voice
  for Seven, Violet and Sinclair (Henry).
- Shiv and Yamato each have 3 takes of 84 with a run of words faster than
  the hero ever speaks. Yamato's are from her 15% speed-up.
- None of the thirty has been listened to one by one. Some were heard in
  matches on 2026-12-12.

## 12. Chat as it is typed (2026-12-12)

The first whole matches with the mod on gave 115 real chat messages
(text only, kept on the author's machine, not in this repository) and one
complaint by ear: numbers sounded like the wrong word, and slurred, in
every voice. The messages are not like the test sentences. The typical one
is two words long, and most of the words are slang.

What that showed, and what was changed in `text.py`:

- **The spell fixer did more harm than good.** On those messages it made
  15 wrong words against 6 real repairs: "ulting" became "quilting", "sus"
  became "sums", "theres" became "threes". It now leaves a short unknown
  word alone unless it is one letter-swap from a very common word, knows
  chat slang and contractions typed without their apostrophe, and gives
  slang a pronunciation so that it is not spelled out letter by letter.
- **Numbers were never counted.** The check that throws out a take for
  being too long counts letters, and a digit is not one: "679" was allowed
  half a second and cut off at one. Digits are now spelled out as a player
  would say them before anything else sees the text ("4 mid" four mid,
  "3.5k" three point five k, "lvl 12" level twelve, "1 2 3" one, two,
  three). Before, a letter glued to a number went through the shorthand
  table: "3k" was said "three okay".
- **Commas.** Chat is typed without them and said without them it runs
  together. They are added only where a speaker nearly always pauses: after
  a greeting, around a set phrase ("good game, well played"), before "but"
  and "because", before a name the line is addressed to, between call-outs
  ("two top, one mid"). The word lists are closed on purpose.
- A message with no words in it ("?") is not sent to the engine, which
  refused it, and the game's `*****` is dropped (since then it is bleeped: see
  [development.md](development.md#starred-out-words)).

### Numbers, measured

Six voices said 21 number lines twice each, with the old text handling and
the new, and the recogniser of `dlv-eval` transcribed every take
(`data/tmp/chat/numbers_check.py`). A take counts as right when the
number's words are in the transcript, "for" counting as "four" and "to" as
"two". Over all lines the number was heard in 69% of 252 takes before and
79% after.

| Typed | Before | After |
|---|---|---|
| 679 | 2 of 12 | 10 of 12 |
| 3.5k souls | 0 of 12 | 12 of 12 |
| lvl 12 | 7 of 12 | 11 of 12 |
| 1 2 3 | 8 of 12 | 10 of 12 |
| 4 mid | 9 of 12 | 10 of 12 |
| 3 green | 4 of 12 | 5 of 12 |
| 4 on green | 6 of 12 | 6 of 12 |
| ult in 30 | 7 of 12 | 7 of 12 |
| need 2 more | 3 of 12 | 3 of 12 |
| i have 9 kills 0 deaths | 5 of 12 | 5 of 12 |

What the text change could fix, it fixed. What is left is short lines:
"three green" is heard as "sweet green", "thirty" as "dirty", "zero
deaths" as "hero deaths", whether the number is typed as a digit or a word.

### Short lines: tried, and not settled

- **It is not the trimming.** Takes as the engine returns them and as they
  are trimmed of silence are heard the same (90 pairs, three voices).
- **No setting helped beyond noise.** On 16 short lines in four voices,
  three takes each: the number was heard in 66% of takes as now, 66% at
  temperature 0.7, 70% with top_k 5, 67% slowed by a tenth, and 70% when
  three takes were made and one no quicker than the hero's own short lines
  was kept. Nothing was changed.
- **The recogniser is a poor judge here.** Given 240 of the heroes' real
  recordings of two or three words, it gets the whole line right for 60%.
  So how much worse a synthesised short line is than a real one is not
  known from this, and it needs ears. Clips for that are made by
  `data/tmp/chat/clips.py` (the real messages, before and after) and
  `numbers_check.py`.

### Every voice on the same real lines (2026-12-13)

Until now each real message had been spoken only by the hero that typed it,
so 21 of the 45 voices had never said one. All 45 were given the same 91
messages (every distinct one from the matches), one take each, through the
path the chat server uses, and the takes were transcribed.

- **Nothing failed:** 4,095 of 4,095 were spoken. 171 were the hero's own
  recording ("brb", "gg") and were not scored.
- **Most voices are one pack.** Leaving out laughs and one-word messages, the
  recogniser gets 22% to 27% of words wrong for the middle half of the
  voices (median 24%), which is what it does with the heroes' real two- and
  three-word recordings (23%). It cannot rank voices inside that pack.
- **Four stand out:** Drifter 40%, Seven 36%, Violet 35%, Bebop 35%. Drifter's
  takes lose whole words ("good game, well played" heard as "good ten, well
  paid"); Seven's run half again as long as the usual voice's for the same
  words. Graves (14%) and Nurse Harrow (16%) are the clearest.
- **Laughs are weak nearly everywhere.** "lol", "lmao" and "haha" become
  "ha ha ha", which only The Doorman and Baba have a recording for. Of 164
  synthesised laughs the recogniser heard a laugh in 62, and in none of them
  for 22 of the 43 voices; in Victor's half-second ones it hears nothing.

None of this was listened to. The takes, with what the recogniser heard
beside each, are made into pages by `data/tmp/chat/all_heroes.py` and
`all_pages.py` (`data/samples/chat_all/index.html`).

## 13. NVIDIA and Windows (2026-12-15)

The setup was rewritten in Python so that one command works on both systems.
What had to be found out:

| Question | Answer |
|---|---|
| Is there a PyTorch 2.8.0 for every combination? | CUDA 12.6 and 12.8 builds for Windows and Linux. ROCm 6.4 for Linux only, so AMD on Windows is out |
| Which CUDA build? | 12.6, except for cards of compute capability 12 (RTX 50 series), which it does not know: 12.8 |
| Do GPT-SoVITS's requirements install on Windows without a compiler? | Not as they are: `pyopenjtalk` and `jieba_fast` have no Windows builds. They serve Japanese and Chinese, so the packages for other languages are left out. `jieba_fast` is imported at start whatever the language; plain `jieba`, which has the same functions, stands in for it |
| Does leaving them out change English? | No. Fifteen test lines give identical phonemes in the old installation, a new one on Linux and one on Windows |

Tested on Windows: there is no Windows machine here, so a Windows Python
3.12, Windows `uv` and the Windows builds of every package were run under Wine,
on the processor. The unit tests, `dlv-setup` from nothing, `dlv-install`
against a stand-in game folder, extraction of one hero, the watcher's round
(game starts, voices start, game closes, voices stop) and removal all worked,
and six spoken lines were as clear to the speech recogniser as the same six
made on Linux.

The versions in this table were replaced a day later (section 14).

**Not tested:** Windows itself, any NVIDIA card (the code that asks for its
memory has only met a stand-in), the game under Windows, and training on
either.

## 14. PyTorch 2.15 on every system (2026-12-16)

PyTorch went from 2.8.0 to 2.15.0, the same version for every system and make
of card. The reason was AMD cards on Windows, which 2.8 has no build for. 2.16
was out, but without an AMD build for Windows. No voice was retrained: the
weights are plain numbers and load as they are.

| What changed | What was done |
|---|---|
| `torchaudio.load` needs TorchCodec from 2.9 on | Our own, with soundfile (`scripts/gsv_site/sitecustomize.py`) |
| AMD's builds come from AMD's own index, in parts for each chip | `gpu.py` finds the chip: from the driver's files on Linux, from `clinfo` on Windows |
| A sentence of a length not met before took 0.4 s longer, up to 1.4 s: AMD's convolution library (MIOpen) prepares itself for each length | The sound half gets whole steps of 32 frames, and meets each step once at the start, which makes the start 6 s longer (`scripts/gsv_api.py`) |
| Finding the letters for a bleep took 1.5 s on eight threads | One thread for each take: 0.14 s |
| The CUDA build (13.2) starts at the GTX 16 and RTX 20 series and needs driver 580 | `dlv-setup` says so for an older card or driver. The GTX 10 series is no longer supported |
| PyTorch for Windows needs a newer Microsoft C++ runtime | The `msvc-runtime` package is installed with it |

On NVIDIA cards upstream takes a faster way through the GPT half (CUDA graphs),
with sampling of its own and a second copy of the model. No voice was ever
measured on it, so it is switched off. And if PyTorch cannot use the card,
upstream speaks on the processor without saying so; our server stops instead.

**The voices are the same.** The real chat lines of section 12 were spoken
again by 44 voices with the seeds of the earlier takes (the last 23 with the
changes under "Faster bleeps"). Of 5,896 takes 5,766 are the same recording: as
long to the sample, and different by so little that it should not be heard. Of
the other 130, nearly all came out a few hundredths of a second longer or
shorter (0.22 s at most), and the recogniser gets as many of their words wrong
as before (29% both times).

**Speed,** from the request to the finished line, medians on an RX 7900 XTX:

| | 2.8 | 2.15 |
|---|---|---|
| Vyper, plain line | 0.39 s | 0.35 s |
| Vyper, with a bleep | 0.84 s | 0.97 s |
| Rat King, plain line | 0.59 s | 0.55 s |
| Rat King, with a bleep | 1.03 s | 1.19 s |

**NVIDIA, without a card:** the real builds were installed for Linux and (under
Wine) for Windows by `engine.py`. Both load, both list support for compute
capability 7.5 to 12.0, both refuse to start when the card cannot be used, and
both speak on the processor. **Not tested:** any NVIDIA card, an AMD card on
Windows, Windows itself, and training on 2.15.

### Faster bleeps

A line with a bleep took 1.01 s, against 0.45 s for a plain one. Where it went,
for four takes:

| Step | Before | Now | What changed |
|---|---|---|---|
| Prosody of four takes | 0.37 s | 0.37 s | |
| Sound of four takes | 0.17 s | 0.05 s | All but the last step is done for all takes at once. The last, the waveform, runs in half precision, which no longer crashes |
| Finding the letters | 0.38 s | 0.02 s | On the card, not the processor |
| Placing the tone | 0.05 s | 0.01 s | Only the chosen take is made; sums with `math.sumprod` |

| 90 bleeped and 72 plain lines, three heroes | Median | Slowest |
|---|---|---|
| Bleep, before | 1.01 s | 1.52 s |
| Bleep, now | 0.48 s | 0.65 s |
| Plain, before | 0.45 s | 0.81 s |
| Plain, now | 0.41 s | 0.64 s |

- **The slow ones** came from MIOpen remembering its preparations for each
  thread apart, while requests ran on whichever was free. All work for the card
  is now on one thread. The lengths are met in the background after the start
  (14 s), so the server is up after 7 s and not 13.
- **The sound is the same.** Of 174 takes all are as long to the sample. The
  difference is 49 dB under the speech, from half precision; the rest is at 85
  dB or lower. The card finds 99% of the letters where the processor did.
- **The recogniser needs the true length of each take.** It normalises over the
  whole recording, so silence added to make takes equal moved one letter in
  four, until it was left out of that sum.
- **Half precision is used on the RX 7000 series only,** where it was tried.
- **Video memory** is the same with four voices, and 0.12 GB more with one.
- **Two takes instead of four** save another 0.07 s, but the fainter sound
  beside the bleep is then 3 dB weaker on average (-21.7 against -18.7 dB).
- **What did not help:** recording a whole step of the prosody half and
  replaying it (a HIP graph). It writes the same tokens, at the same 7 ms each:
  the card is what takes that long to start a step's several hundred small jobs.
  For the same reason a compiled language would not help there. The search for
  the letters was compiled code already.

## 15. Open questions

- **In-game chat** has been through whole matches, other players'
  messages included ([in-game.md](in-game.md)). How much a capped frame
  rate speeds the speech up has not been measured.
- **Short lines.** Most chat is two or three words, and those are the
  lines the model says least clearly (section 12). Nothing tried so far
  helps, and the measurement is too weak to say how bad it is.
- **Laughs.** "lol" is among the commonest things typed, and a synthesised
  "ha ha ha" is not heard as a laugh in half the voices (section 12). A
  recorded laugh per hero, as The Doorman and Baba have, is the likely fix;
  which heroes have a usable one in their files has not been looked at.
- **The audition's shout.** It scores "!!" candidates in a way that lets
  the "!" clips win again (section 11); every hero so far was corrected by
  hand.
- **Accents.** Nothing measured says whether Yamato's, Solomon's, Silver's
  or Nurse Harrow's accent came through.
- **Do pings help or hurt** the character's delivery when included in
  training? Leaving them out of Vyper's prosody half slowed her as much as
  any other subset did, and nobody has listened for a difference in character.
- **Epoch counts are upstream defaults**, not tuned. For Vyper more epochs
  meant faster speech. GPT checkpoints at 5, 10 and 15 epochs are kept in
  `tools/GPT-SoVITS/GPT_weights_v2ProPlus/` for comparison.
- **Lash and Dynamo** show the same rush as Vyper did, to a smaller degree,
  and have not been changed.
- **Voice actors and Valve own this material.** Extracted audio is never
  committed or uploaded. Trained weights are published separately at the
  author's decision (see "Published voices" in
  [development.md](development.md)); that carries a risk the author has
  accepted, and it does not extend to the recordings.

## Sources

- [Source 2 Viewer — exporting sounds](https://s2v.app/ValveResourceFormat/guides/exporting-sounds.html), [command line](https://s2v.app/ValveResourceFormat/guides/command-line.html)
- [Deadlock wiki — transcription style guide](https://deadlock.wiki/Deadlock:Style_guide/Transcription) (location of caption files)
- [bilibili/GPT-SoVITS README](https://github.com/bilibili/GPT-SoVITS) (version notes, install options)
- [Instavar — Which TTS model should you use? (2026)](https://instavar.com/research/tts/choose-a-tts-model) (fine-tuning experience across models, one tester, one voice)
- [Baseten — Fine-tuning Qwen3-TTS](https://www.baseten.co/blog/fine-tuning-qwen3-tts-for-high-quality-voice-cloning/)
- [gokhaneraslan/chatterbox-finetuning](https://github.com/gokhaneraslan/chatterbox-finetuning)
- [PyTorch ROCm wheel index](https://download.pytorch.org/whl/rocm7.2)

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
   several clips played back to back (`heroes.py` takes a list).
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
   laughter. A hero can name such a clip (`laugh` in `heroes.py`); it is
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
- jobs go through a queue (`scripts/run_queue.sh`), one at a time.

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
per hero in `heroes.py` either way. Most of what is left for everyone is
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
  in `heroes.py`) takes off about a tenth. Leaving out pings does the same and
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

## 11. Open questions

- **In-game chat** works for one's own messages ([in-game.md](in-game.md)).
  Other players' messages and a whole match have not been seen, and how
  much a capped frame rate speeds the speech up has not been measured.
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

# Developer guide

How the mod works inside, how to set it up from source, and how to train and
add a hero. The short introduction for players is the
[README](../README.md).

It runs outside the game for now: a local web page where you pick a hero and
type. The heroes it can speak as are listed in
[src/deadlock_voice/config/heroes.yaml](../src/deadlock_voice/config/heroes.yaml); who each one
is and how their voice was set up is in [docs/heroes/](heroes/). Hooking it to
in-game chat is a later step. Background, model choice and open questions are
in [docs/research.md](research.md).

## How a message becomes audio

1. The message is turned into the words to say (`text.py`), with rules
   checked against chat typed in real matches, which is short, unpunctuated
   and full of slang:
   - Emoticons are dropped; a message with no words left ("?") is not spoken.
   - A word the chat has starred out is bleeped ([below](#starred-out-words)).
   - Chat shorthand is said in full ("gg" → "good game", "theres" →
     "there's", "dc" → "disconnect").
   - Spelling is corrected by a checker that knows the game's vocabulary: the
     hero's own words ("crumbun" → "crumbum") plus every hero name, item name
     and term the cast shares. It only touches long words and swapped letters
     in very common ones ("teh"). A short unknown word is left as typed: in
     real chat it is slang or a name far more often than a typo, and
     "correcting" it put a different word in the speaker's mouth ("sus" →
     "sums", "ulting" → "quilting").
   - Digits become number words ("4 mid" → "four mid", "20k" → "twenty k",
     "1v3" → "one v three").
   - Commas go in where a speaker would pause and the typist put nothing:
     after a greeting, around set phrases ("good game, well played"), before
     "but" and "because", before a name or "man" at the end, between
     call-outs ("two top, one mid").
   - Stretched words are cut back ("noooo" → "no").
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

### Starred-out words

"what the `****` are you doing" is heard as "what the f-*bleep*-k are you
doing" (`bleep.py`):

1. The swear is guessed from the number of stars, any letters left standing
   (`f**k`, `****ing`) and the words around it. Stars and nothing else are
   only guessed to be a word the chat stars out. That is Steam's filter, whose
   list of patterns is on the player's disk
   (`resource/filter_profanity_<language>_cached.txt` in Steam's folder on
   Windows, `ubuntu12_32/resource/` on Linux). By default it stars the words
   around "fuck", "cock", "cunt" and "cum" and leaves "shit" and "ass"
   standing, so `holy ****` is "holy fuck". Where the list is not found, those
   defaults are assumed. `uv run python -m deadlock_voice.bleep` shows which
   list was read and which words it leaves to guess.
2. The hero says the whole sentence with that word in it, four times over. The
   takes are made together.
3. A small speech recogniser finds where each letter is, and the middle of the
   word is replaced by a tone. The take in which the sounds
   left on either side are clearest is played.

A slur may be what the stars hide, so nothing is guessed where one would fit as
well ("you `****`", `n****r`): that word is bleeped from end to end, over a
harmless one. The guessed word is never played uncovered. If it cannot be found
in the sound, the sentence is spoken without it. Swears that the chat leaves
standing are spoken as they are.

Such a sentence takes about 0.5 s to make, and one without stars 0.4 s. On a
card with 10 GB or less the recogniser runs on the processor, which adds some
0.3 s ([how it was made faster](research.md#faster-bleeps)).

Not yet checked: whether the game shows one star for each letter, which the
guesses rely on. It does not star out the player's own messages, so this needs
someone else's.

## Setup

Needs `uv`, Deadlock installed through Steam, and an NVIDIA or AMD card with
its maker's driver (developed on an RX 7900 XTX under Linux; which cards and
drivers do: [README](../README.md#requirements)). On Linux `ffmpeg` has to be
installed as well; on Windows it is fetched. Every command is the same on both
systems, and so is the PyTorch version.

`./install.sh` (`install.bat` on Windows) does everything up to a working mod
([in-game.md](in-game.md#installing-and-updating)).
Step by step, for one hero:

```sh
uv run dlv-setup                      # GPT-SoVITS, PyTorch for your card, base models
uv run dlv-extract --hero ratking     # voice lines + subtitles out of the game, ~10 s
uv run dlv-download --hero ratking    # the published voice, 330 MB ...
uv run dlv-train --hero ratking       # ... or train it yourself: roughly 35 minutes
uv run dlv-chat                       # then open http://127.0.0.1:8765
uv run dlv-eval --name check          # optional: measure pauses, intensity and glitches
```

`dlv-setup` picks the PyTorch build from the card it finds, and takes the one
with the most memory if there are several. `--gpu nvidia`, `amd` or `cpu`
overrides it (`cpu` is far too slow for a game, but enough to see that things
work). What was chosen is kept in `tools/gsv-venv/engine.json`. The versions
it installs are settings: the GPT-SoVITS commit and the engine's Python in
`config/engine.yaml`, PyTorch in `config/hardware.yaml`.

Extracted audio is not in the repository, so on a fresh clone the extract step
is repeated for every hero in `heroes.yaml`. Trained weights are not in it
either: download them (`dlv-download` without `--hero` fetches every hero, see
[Published voices](#published-voices)) or train your own. `--hero` takes the
codename the game files use (`viper` for Vyper, `priest` for Venator, ...).

`dlv-chat` works before training too; it then uses the untrained base model
(the page says so), which copies the timbre of a reference clip but not the
accent.

## Adding a hero

1. `uv run dlv-extract --hero <codename>`. Codenames are the folder names
   under `sounds/vo/` in the game archive; `data/game_terms.json` (written by
   the extract step) maps them to display names.
2. See how the front end reads the hero's unusual words and fix the wrong
   ones in `pronunciations.rep` *before* training (below).
3. `uv run dlv-add-hero <codename>` trains the hero, tries candidate
   reference clips for each intensity level and saves the best
   (`dlv-eval --audition --apply`), then measures pauses, intensity, speaker
   similarity and intelligibility (`dlv-eval --name auto`). About 45 minutes.
   The three steps can also be run by hand.
4. Add the hero to `heroes.yaml`. A name is enough: the saved audition picks are
   used for anything left unset. Replace them with clips of your own choosing
   if the automatic ones are out of character, and set `sentence_pause` to
   the value the evaluation printed.
5. Read the evaluation before trusting the automatic picks. What went wrong
   most often over fifteen heroes: the same clip chosen for "!" and "!!", so
   that "!!" does nothing (pick a louder one, or join two short shouts with
   `--also a+b`); and typed commas vanishing for a fast talker (try
   `comma_retries`, and a calm reference in which the hero really pauses at
   a comma). Check the pace line as well: a fast talker's model can outrun
   the hero (Vyper's said short sentences a quarter faster than her average),
   which `train_slowest` and `speed` correct. [docs/heroes/](heroes/) has a
   worked page per hero.

### Long runs on a desktop machine

Training shares the video card with the desktop, so:

- One GPU job at a time. `uv run dlv-add-hero <codename> <codename> ...` does
  several heroes, one after another.
- It keeps the machine awake until it ends (on Linux with a systemd lock
  against sleep, idle actions and the lid switch), and says so if it cannot.
  With `--background` it carries on after the terminal is closed; follow it in
  `data/logs/status.txt`, and end it with `uv run dlv-add-hero --stop`. The
  installer starts it this way for someone who chose to train the voices
  ([in-game.md](in-game.md#training-the-voices-in-place-of-downloading-them)).
- Every job is capped at 75% of the card and stopped if the card has under
  2 GiB free. Before this, one training run on a hero with long lines took
  all the video memory, the compositor crashed, and the laptop went to sleep
  for the night with the job half done.

## Published voices

Trained voices are published at
[huggingface.co/the-iron-ryan/deadlock-voice-chat](https://huggingface.co/the-iron-ryan/deadlock-voice-chat),
one folder per hero:

| File | What it is |
|---|---|
| `gpt.ckpt`, `sovits.pth` | The two halves of the fine-tuned model, 330 MB together |
| `delivery.json` | How each of the hero's lines was measured to be delivered: for every clip id, one punctuation mark per word and a forcefulness score |

No audio and no line text is published. Reference clips come out of your own
copy of the game, and `delivery.json` is applied to your own subtitles so that
they are labelled the way they were where the voice was tuned (43 of the 63
reference clips in `heroes.yaml` are labelled differently from their subtitle).
94 of the 25,631 lines cannot be rebuilt that way and keep their subtitle's
punctuation: numbers written in digits, and initialisms that are spelled out.
None of them is a reference clip named in `heroes.yaml`.

```sh
uv run dlv-download                 # every hero, 14.8 GB
uv run dlv-download --hero haze     # one hero; repeat --hero for more
```

It skips what is up to date, replaces an earlier download, and leaves a voice
you trained yourself alone unless you pass `--force`. For a hero you have
trained here, your own `labels.json` is used in place of the downloaded
`delivery.json`.

### Releases

A release is a git tag on the Hugging Face repository (`v1`, `v2`, ...) and is
never changed once published. `weights.release` in `config/release.yaml`
names the one the code expects. Reference clips and pauses in `heroes.yaml` are tuned against
particular weights, so settings and weights are released together, and every
commit of this repository knows which voices go with it. `dlv-chat` says at
start-up when a downloaded voice is from another release.

To publish one (needs write access to the Hugging Face repository; log in with
`hf auth login`):

1. Retrain or add heroes and tune their settings in `heroes.yaml`.
2. Raise `weights.release` in `config/release.yaml`.
3. `uv run dlv-upload --dry-run` lists what differs from what is published.
   `uv run dlv-upload -m "Vyper retrained"` uploads those files as one commit
   and tags it.
4. Commit `release.yaml` and `heroes.yaml` together and push.

Only `gpt.ckpt`, `sovits.pth` and `delivery.json` of the heroes in `heroes.yaml`
are ever uploaded. Old releases stay downloadable (`--release v1`) and count
toward the repository's storage.

## What goes where

| Path | Contents |
|---|---|
| `src/deadlock_voice/extract.py` | Game files → `data/dataset/<hero>/` (wavs, `manifest.jsonl`, `lexicon.json`) |
| `src/deadlock_voice/gsv.py`, `scripts/gsv_api.py` | Drives GPT-SoVITS: dataset prep, training, and its HTTP server with our additions (several voices held on the card at once, several takes of a sentence in one request) |
| `src/deadlock_voice/engine.py` | `dlv-setup`: installs GPT-SoVITS, the PyTorch build for the card, and the base models |
| `src/deadlock_voice/system.py`, `src/deadlock_voice/gpu.py` | Everything that differs between Linux and Windows, and between NVIDIA and AMD |
| `src/deadlock_voice/text.py` | Chat as typed → the words to say: shorthand, game-aware spell checker, numbers, commas |
| `src/deadlock_voice/prosody.py`, `scripts/gsv_prosody.py` | Measures how each clip is delivered and relabels its transcript to match |
| `src/deadlock_voice/config/heroes.yaml`, `src/deadlock_voice/heroes.py` | The hero list: display name, reference clips, sentence pause, and per-hero extras (a recorded laugh, comma retries, speed, training on the slower lines only, joining over an echo, clips never to imitate) |
| `src/deadlock_voice/bleep.py` | Words the chat has starred out: guessing them, and putting the bleep over the middle |
| `src/deadlock_voice/voice.py` | The replay / sentence-split / reference-pick / synthesise pipeline |
| `src/deadlock_voice/evaluate.py` | `dlv-eval`: checks the model obeys punctuation; auditions reference clips |
| `docs/heroes/` | Per hero: who they are (from the Deadlock wiki), how they talk, and what was configured because of it |
| `src/deadlock_voice/server.py`, `web/` | The chat page and `POST /api/speak` |
| `src/deadlock_voice/game.py`, `src/deadlock_voice/addon.py`, `addon/` | Chat from inside the game: the listener and playback, and the add-on that reports chat to it (`dlv-addon`). See [in-game.md](in-game.md) |
| `src/deadlock_voice/install.py`, `src/deadlock_voice/autostart.py` | Installing or updating the mod in one step (`dlv-install`), and the watcher that starts the voices with the game and stops them after it (`dlv-autostart`) |
| `install.sh`, `install.bat`, `scripts/update.sh`, `scripts/update.bat` | What people run: they find or fetch `uv` and start `dlv-install` (the update scripts with `--update`) |
| `src/deadlock_voice/wizard.py` | What the installer's two front ends share: what was found on the PC, the rows and menus, the review, and running the plain installer and following its output |
| `src/deadlock_voice/tui.py`, `src/deadlock_voice/gui.py`, `src/deadlock_voice/logo.py` | The installer's pages in a terminal (Textual) and as a window (tkinter), and the logo drawn in a terminal |
| `launcher/` | `DeadlockVoiceChatSetup.exe`, the one file Windows users download. See [The installers](#the-installers) |
| `tests/` | The add-on's script against fake game panels (Node); the listener's decisions, the order and spacing of what is played, which voices are kept on the card, and the installer's pages walked through with a stand-in installation (Python) |
| `src/deadlock_voice/weights.py` | `dlv-download` and `dlv-upload`: published voices as tagged releases on Hugging Face |
| `src/deadlock_voice/config/pronunciations.rep` | Phoneme overrides for words the TTS front end gets wrong |
| `src/deadlock_voice/config/*.yaml`, `src/deadlock_voice/config.py` | Every setting and data table, one file for each area (chat, bleep, synthesis, voice, engine, hardware, release, installer, add-on, evaluation, prosody), read once when the code starts |
| `src/deadlock_voice/assets/`, `addon/panorama/layout/` | The installer's pictures, its style sheet and the systemd unit as plain files, and the pieces of XML the add-on puts into the game's layouts |
| `src/deadlock_voice/files.py`, `src/deadlock_voice/audio.py` | Reading and writing JSON and wav files, shared by everything else |
| `src/deadlock_voice/paths.py` | Where things are: the project's own folders, the game's folder and Steam's word-filter lists |
| `scripts/gsv_g2p.py`, `scripts/gsv_phones.py` | What the front end makes of a word, and what the actors actually say |
| `scripts/gsv_eval.py`, `scripts/gsv_similarity.py`, `scripts/gsv_speaker.py`, `scripts/gsv_prosody.py` | The measurements behind `dlv-eval`: speaker similarity, word errors, timing and pitch |
| `eval/chat_lines.txt` | Fixed test sentences for comparing models |
| `src/deadlock_voice/add_hero.py` | `dlv-add-hero`: train, audition and evaluate heroes one after another, with the machine kept awake; `--background` and `--stop` for a run that carries on by itself, which is what the installer's **Start training** begins |
| `scripts/gsv_site/` | Caps the video memory of every GPT-SoVITS subprocess |
| `data/`, `models/`, `tools/` | Git-ignored: extracted audio, trained weights, GPT-SoVITS itself |

The audio belongs to Valve and its voice actors. It is never committed or
uploaded: everyone extracts it from their own copy of the game. Trained
weights stay out of git as well (about 300 MB per hero).

## The installers

`install.py` is the only code that installs. The pages people see, in a
terminal (`tui.py`) or as a window (`gui.py`), collect choices, then run
`python -m deadlock_voice.install --yes …` as a child process and follow its
`== <step>` lines (`wizard.Runner`). Everything both show comes from
`wizard.py`, so the two cannot drift apart, and a new option goes there first.

```sh
./install.sh --plain                  # the plain installer, asking in the terminal as before
./install.sh --gui                    # the window (made for Windows; plain-looking with uv's Linux Python)
uv run python -m unittest discover -s tests -p "test_tui.py"   # the pages, driven without a terminal
```

How many voices are recommended for a card is `voices.tiers` in
`config/hardware.yaml`, and how the settings page words those choices is
`voice_tiers` in `config/installer.yaml`: keep the two in step.
Training the voices in place of downloading them is `--train` in `install.py`
(`training.minutes_per_voice` and `training.card_gib` in
`config/installer.yaml` are what its warning states, `disk.trained_voice_gb`
there the disk space); the last page's button calls
`install.start_training`, which the tests replace so that none of them trains.
The logo's files (`src/deadlock_voice/assets/images/`, `launcher/setup.ico`)
are made from `docs/images/` by `uv run --with pillow python scripts/render_logo.py`.

**The Windows program** (`launcher/setup.c`, with its own ZIP reader in
`unzip.h`) runs before Python exists on the PC. It asks for a folder, downloads
the code of the release it was built for, fetches a pinned `uv` into
`tools\uv` (SHA-256 checked), and starts `uv run dlv-install --gui`. The Zig
compiler, which comes as a Python package, builds it on any system:

```sh
uv run --with ziglang python launcher/build.py                    # a trial build: installs the master branch
uv run --with ziglang python launcher/build.py --version v1.2.0   # as a release is built
```

- `DeadlockVoiceChatSetup.exe --check --dir FOLDER` does the downloading and
  unpacking without any window and says what it found; the tests on GitHub
  run this. `DLV_SETUP_SOURCE` and `DLV_SETUP_UV` name a ZIP on disk to take in
  place of a download.
- To move to a newer `uv`, change `UV_VERSION` and `UV_SHA256` in `setup.c`
  (the checksum is the `.sha256` file next to the ZIP on uv's release page).
- Pushing a tag such as `v1.2.0` makes `.github/workflows/release.yml` build
  the program for that tag and attach it to the tag's release on GitHub. It is
  not kept in git, and it is not signed.

## Adding a word the voice mispronounces

Add a line to `src/deadlock_voice/config/pronunciations.rep` (ARPAbet, same notation
as CMUdict) and restart `dlv-chat`. If the word appears in the hero's own
lines, retrain as well so the model learns it against the right phonemes.

Two scripts help, both run with `tools/gsv-venv/bin/python`:

- `scripts/gsv_g2p.py words.txt` prints the phonemes the front end produces
  for each word it has to guess at.
- `scripts/gsv_phones.py venator` prints what a phoneme recogniser hears in
  the game's recordings of that word, so a name is spelled the way the actors
  say it ("OSIC" turned out to be said letter by letter).

The file is shared by all heroes.

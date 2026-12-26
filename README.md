<h1 align="center">
  <img src="docs/images/logo.png" width="800" alt="Deadlock Voice Chat">
</h1>

## What is this?

Ever had a match where people flame in chat? Call you names and tell you that you're trash? Well, now, with the power of AI, you can have chat spoken aloud - and in the voices of all your least favorite heroes!

This is a fully functioning Deadlock mod that parses game chat and plays it in each character's voice, trained with GPT-SoVITS. This repository only contains the mod's source code; see the [Install](#install) section for details on how to pull the pre-trained character voice weights from Hugging Face.

## Heroes

Every playable hero has a voice so far. Some are better than others, and some are still a WIP.

How each one was set up, and what is weak about it, is on its
[hero page](docs/heroes/).

## Requirements

The main limit is video memory (VRAM), because the voices share your graphics
card with the game.

| | Minimum | Recommended |
|---|---|---|
| **VRAM** | 8 GB | 16 GB, or 24 GB at 4K |
| **Graphics card** | NVIDIA or AMD | The same |
| **Memory (RAM)** | 16 GB | 32 GB |
| **Storage** | 50 GB free | 50 GB free, on an SSD |
| **System** | Windows 10 or 11, or Linux | The same |

You also need Deadlock installed through Steam.

- **How much VRAM the voices use:** about 2.3 GB with one voice loaded, and
  0.8 GB more for each extra one. All twelve heroes of a match take around
  11 GB.
- **With less VRAM, every hero still speaks.** Fewer voices stay loaded, and a
  hero whose voice is not loaded takes a second or two longer. The installer
  picks 1, 6 or 12 voices to suit your card, and you can change that there
  ([details](docs/in-game.md#video-memory)).
- **On an 8 GB card** the installer picks 1 voice. Play at 1080p and set the
  game's textures to Medium or lower. This should fit going by the
  measurements, but nobody has tried it in a match yet.
- **Laptops:** the laptop's own graphics card is used, not the graphics built
  into its processor. If you use two AMD cards in turn (the laptop's own and
  an external one, say), run the installer once with each connected: it adds
  what the second card needs and keeps the first. The recommended number of
  voices then follows whichever card is in use.
- **NVIDIA cards:** a GTX 16, RTX 20 or anything newer, with driver 580 or
  later. The GTX 10 series and older do not work.
- **AMD cards on Windows** need Windows 11.
- **What has been tested:** only a 24 GB Radeon RX 7900 XTX with 32 GB of RAM,
  on Linux. The other figures are estimates.
- **NVIDIA and Windows are experimental.** The Windows version, its installer
  included, has been run only in a compatibility layer (Wine), without a
  graphics card and without the game. No NVIDIA card has been tried
  yet, nor an AMD card on Windows. If you try any of these, please open an
  issue and say how it went.

## Install

Close Deadlock first.

**Windows**

1. Download `DeadlockVoiceChatSetup.exe` from the
   [Releases page](https://github.com/the-iron-ryan/deadlock-voice-chat/releases)
   and run it.
2. Windows may say that it "protected your PC", because the program is not
   signed. Choose **More info**, then **Run anyway**.
3. Choose where the mod goes, then follow the installer's window.

Or, without that program: download this repository (**Code → Download ZIP**,
then unpack it) to a place where it can stay, and double-click `install.bat`.

**Linux**

1. Install `ffmpeg` with your package manager.
2. Download this repository (`git clone`, or **Code → Download ZIP**) to a
   place where it can stay.
3. In that folder, run:

   ```sh
   ./install.sh
   ```

| In a terminal | On Windows |
|---|---|
| ![The installer in a terminal: the list of heroes to tick](docs/images/installer-terminal.png) | ![The installer's window on Windows](docs/images/installer-windows.png) |

The installer finds your graphics card and your copy of Deadlock, and lets you
choose:

- **which heroes' voices to download** (all 45 are 14.8 GB);
- **or to train the voices yourself** in place of downloading them. That takes
  about 45 minutes a voice (34 hours for all 45), about 115 GB of disk space
  for all of them, and a large graphics card: 16 GB of video memory or more.
  Downloading is the default. If you choose to train, the installer's last
  page has a **Start training** button;
- **how many voices to keep loaded** on the graphics card: 1, 6 or 12, with
  the one that suits your card already picked;
- whether to put the add-on into the game's folder, after showing what that
  changes.

Then it sets up the speech engine, the voices, each hero's lines from your own
game files, the add-on, and starting with the game. If it is interrupted, run
it again: finished steps are skipped and downloads resume.

Everything is fetched by [uv](https://docs.astral.sh/uv/), which brings Python
with it. If you do not have uv, the scripts ask before installing it, and the
Windows program keeps its own copy inside the mod's folder.

**To update**, after a Deadlock update or after getting new code, run
`scripts/update.sh` (`scripts\update.bat` on Windows). It repeats the
installation with the choices you made and asks nothing. To change those
choices, run the installer again.

**To uninstall**, run `uv run dlv-autostart remove`, then
`uv run dlv-addon remove`, and delete the folder.

**Without the questions:** `uv run dlv-install --yes` installs everything
without asking. `--hero haze --hero bebop` limits it to those voices,
`--voices 6` sets how many stay loaded, `--train --start-training` trains the
voices here and downloads none, and `uv run dlv-install --help` lists the
rest.

## Usage

Once installed there is nothing to start: launch Deadlock, and typed chat is
spoken in the voice of the hero whose player typed it
([more below](#in-the-game)).

There is also a chat page in your browser, for trying the voices without the
game. Start it from the repository folder:

```sh
uv run dlv-chat
```

Wait until the terminal prints `Ready.`, then open <http://127.0.0.1:8765>.

1. Pick a hero under **Chatting as**. Only heroes whose voice lines you have
   extracted are listed.
2. Type a message (up to 300 characters) and press Enter or click **Speak**.
3. It plays as soon as it is ready. **Play again** repeats it.

Under each message the page shows what was spoken, if shorthand or spelling
was corrected, and whether you heard a synthesised voice or the hero's
original recording (used when the message is a line they say in the game).

If a hero has not been trained yet, the page says "Not fine-tuned yet" and
uses the base model, which copies the sound of the voice but not the accent.

Punctuation controls the delivery:

| You type | You get |
|---|---|
| `,` | a short pause |
| `.` or `...` | a sentence pause |
| `!` | a raised voice |
| `!!` or ALL CAPS | a full shout |

To stop it, press Ctrl+C in the terminal. To use another port, run
`uv run dlv-chat --port 9000`.

## In the game

`uv run dlv-install` builds a small interface add-on from your own copy of the
game, puts it in the game's addons folder (it says what it changes and asks
first), and sets the voices to start whenever Deadlock starts. Details, and how
to take it out again: [docs/in-game.md](docs/in-game.md).

### Settings

The mod's setting is in the game's own settings menu, with the volume
sliders: **Settings → Audio → Volume → Chat Voices (Mod)**. It sets how loud
the hero voices are. A hero says "Voice check" when you let go of the slider,
so you can set it by ear, and the level is remembered.

![The "Chat Voices (Mod)" slider under Volume in Deadlock's audio settings](docs/images/volume-setting.png)

## Voice models

The trained voices are published at
[huggingface.co/the-iron-ryan/deadlock-voice-chat](https://huggingface.co/the-iron-ryan/deadlock-voice-chat)
(14.8 GB for all 45 voices). `dlv-install` fetches them for you. To download
them separately:

```sh
uv run dlv-download                 # every hero
uv run dlv-download --hero haze     # just one; repeat --hero for more
```

Each voice is about 330 MB. It is a [GPT-SoVITS](https://github.com/bilibili/GPT-SoVITS)
v2ProPlus model, fine-tuned on that hero's voice lines. `--hero` takes the name
the game's files use, such as `hornet` for Vindicta; the
[hero pages](docs/heroes/README.md) list them all.

No game audio is included. The mod also needs short clips of each hero for the
voice to imitate, and it takes those from your own copy of Deadlock.

The voices and the code are released together, so each version of the code
downloads the voices it was tuned for. Voices you trained yourself are never
overwritten unless you ask for it with `--force`.

## Training a voice yourself

To train every voice yourself and download none, choose **Train them yourself
on this PC** in the [installer](#install): it leaves the heroes you ticked to
train and starts the training from its last page. It runs in the background
for about 45 minutes a voice; `data/logs/status.txt` shows how far it is, and
`uv run dlv-add-hero --stop` ends it.

You can also retrain a single hero, or train a new one when Valve adds them.
After [installing](#install), close the game and run these, with the hero's
name from the game's files in place of `haze`:

```sh
uv run dlv-extract --hero haze      # get the hero's voice lines from your game
uv run dlv-add-hero haze            # train the voice, then test it (about 45 minutes)
uv run dlv-chat                     # listen to it in your browser
```

- **A new hero** also needs an entry in
  [heroes.yaml](src/deadlock_voice/config/heroes.yaml) before the mod will use it.
- **Training needs more VRAM than playing.** The times and settings here are from
  a 24 GB card. If it stops because the card is full, run
  `uv run dlv-train --hero haze --batch-size 4`, then
  `uv run dlv-add-hero haze --check-only` for the testing part.
- **Listen before you trust it.** The best settings are picked by measurement,
  which can miss a voice that sounds out of character.

The [developer guide](docs/development.md#adding-a-hero) covers each step,
including how to fix mispronounced words.

## How it works

- [Developer guide](docs/development.md): the pipeline, setup from source, adding a hero
- [Hero pages](docs/heroes/): who each hero is and how their voice was set up
- [Research notes](docs/research.md): model choice, measurements, open questions

## Credits and legal

This is an unofficial fan project. It is not affiliated with, endorsed by, or
supported by Valve. Deadlock, its characters and its audio belong to Valve.

**The voice actors.** These voices imitate the performances of Deadlock's voice
actors, who had no part in this project and have not endorsed it. Valve has not
published a full cast list, but the community keeps one on the
[Deadlock Wiki](https://deadlock.wiki/Voice_actors). What you hear is
computer-generated, except when a message matches a line the hero says in the
game: then the original recording is played from your own copy.

**No game audio** is included in this repository or in the voice downloads.

**Built with:**

- [GPT-SoVITS](https://github.com/bilibili/GPT-SoVITS), the speech engine and
  the base models the voices are trained from
- [Source 2 Viewer](https://github.com/ValveResourceFormat/ValveResourceFormat),
  which reads the voice lines out of the game's files
- [DeadLock-Chat-Mod](https://github.com/zerogenkei-max/DeadLock-Chat-Mod),
  which showed how an add-on can read the game's chat
- [symspellpy](https://github.com/mammothb/symspellpy), for correcting typos in
  chat

## License

[MIT](LICENSE), for the code in this repository.

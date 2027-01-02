<h1 align="center">
  <img src="docs/images/logo.png" width="800" alt="Deadlock Voice Chat">
</h1>


https://github.com/user-attachments/assets/791336fc-1782-4f60-a04c-d16337c2da63


<p align="center">
  Check out the full gameplay video <a href="https://youtu.be/y_4KPfNDQsc">here on YouTube</a>.
</p>

## What is this?

Ever had a match where people flame in chat? Call you names and tell you that you're trash? Well, now, with the power of AI, you can have chat spoken aloud - and in the voices of all your least favorite heroes!

This is a fully functioning Deadlock mod that parses game chat and plays it in each character's voice, trained with GPT-SoVITS. This repository only contains the mod's source code; see the [Install](#install) section for details on how to pull the pre-trained character voice weights from Hugging Face.

This mod was written with assistance of an AI agent. All important code lives in the `src` subdirectory, and important agent documentation and research lives within `docs`.

## Heroes

Every playable hero has a voice so far. Some are better than others, and there's a bit of room for improvment still. Stay tuned for updates.

How each one was set up, and what is weak about it, is on its
[hero page](docs/heroes/).

## Requirements

The main limit is video memory (VRAM), because the voices share your graphics
card with the game.

| | Minimum | Recommended |
|---|---|---|
| **VRAM** | 8 GB | 16 GB, or 24 GB at 4K |
| **Graphics card** | NVIDIA or AMD |  - |
| **Memory (RAM)** | 16 GB | 32 GB |
| **Storage** | 30 GB | - |
| **System** | Windows 10 or 11, or Linux |  - |

### Important Details/FAQ

- **How much VRAM do I need?** All twelve heroes of a match take around ~10 GB in high
  quality, and up to ~6 GB in low quality.
- **With a card with less than 20 GB of VRAM, the mod still works.** The installer picks the low quality setting for it, which holds the voices in half precision (on Radeon RX 7000 cards) and takes about half the VRAM. On a small card fewer voices stay loaded in the card's memory; the rest wait in your PC's own memory, so a character that hasn't talked in a while takes about half a second longer to be heard. You can change the setting in the installer
  ([details](docs/in-game.md#video-memory)).
- **NVIDIA cards:** must be a GTX 16, RTX 20 or anything newer, with at least driver v580 or
  later. The GTX 10 series and older cards do not work due to a PyTorch limitation - sorry 1080 Ti fanboys :(


## Install

Close Deadlock first. This is important.

### Windows

1. Download `DeadlockVoiceChatSetup.exe` from the
   [Releases page](https://github.com/the-iron-ryan/deadlock-voice-chat/releases)
   and run it.
2. Windows may say that it "protected your PC", because the program is not
   signed. Choose **More info**, then **Run anyway**.
3. Confirm to open the installer, then follow its window. The mod goes into a
   `DeadlockVoiceChat` folder in your user folder.

**Alternatively**: clone or download this repository (**Code → Download ZIP** if you've never used GitHub,
then unpack it). Double-click `install.bat`, which will run the installer through your terminal.

### Linux

1. Install [ffmpeg](https://ffmpeg.org/download.html) with your package manager.
2. Clone or download this repository and run:

   ```sh
   ./install.sh
   ```

| In a terminal | On Windows |
|---|---|
| ![The installer in a terminal: the list of heroes to tick](docs/images/installer-terminal.png) | ![The installer's window on Windows](docs/images/installer-windows.png) |

The installer locates your GPU and local copy of Deadlock. It'll let you choose the following options/settings:

- **Which heroes' voices to download** (all of them are ~15 GB);
- **OR you can train the voices yourself with your own game files.** Do note that this takes
  *a looong time*, and about 115 GB of disk space for all 45 of them. You'll also need a GPU 
  with at least 16 GB of VRAM.
- **Voice quality**: high (full precision) or low (half precision, about half the VRAM). The best choice will be recommended depending on your GPU's VRAM.

Then it sets up the speech engine, the voices, each hero's lines from your own
game files, the add-on, and starting with the game. If the installer gets interrupted 
for any reason, simply just re-run it. It'll pickup where it left off.

Everything is fetched by [uv](https://docs.astral.sh/uv/), which fetches Python 3.12 and all the required Python packages for the voice server. If you do not have uv, no worries! The installer will fetch the most up to date and compatible version for you.

### Updating

**To update**, after a Deadlock update or after a new release of the `deadlock-voice-chat` mod, run
`scripts/update.sh` (`scripts\update.bat` on Windows). It repeats the
installation with the choices you've already selected from the installer script/executable. To change any of those settings feel free to just run the installer again.

### Uninstalling

**To uninstall**, run `uv run dlv-autostart remove`, then
`uv run dlv-addon remove`, and delete the folder.

## Fun Details

Punctuation will control how things are said:

| You type | You get |
|---|---|
| `,` | a short pause |
| `.` or `...` | a sentence pause |
| `!` | a raised voice |
| `!!` or ALL CAPS | a full shout |

Other fun things:
- If a character has a laugh in their game voice lines (like Doorman or Baba), it'll be played anytime someone types in 'lol', 'haha', 'lmao', etc. 
- If you have Steam profanity filters on, you get a fun comedic bonus. Any profane words that come back as *****, will be bleeped. More specifically, the server will try to guess which specific word it was and attach prefix and suffix sounds. So 'fuck' bleeped will sound like 'f\*\*k' - where the 'f' and 'k' sound still come through. This of course doesn't work for slurs. Slurs will get bleeped out entirely, for any degenerates that would bother to say such things in chat....
- Sinclair has two voices: one for Henry and one for Savanah. Every time Sinclair speaks, the server will randomly choose a voice to use.


## Settings

The mod's setting is in the game's own settings menu, with the volume
sliders: **Settings → Audio → Volume → Chat Voices (Mod)**. It sets how loud
the hero voices are. A hero says "Voice check" when you let go of the slider,
so you can set it by ear. The voice volume will be remembered between game launches.

![The "Chat Voices (Mod)" slider under Volume in Deadlock's audio settings](docs/images/volume-setting.png)

## Voice models

The trained voices are published at
[huggingface.co/the-iron-ryan/deadlock-voice-chat](https://huggingface.co/the-iron-ryan/deadlock-voice-chat)
(14.8 GB for all 45 voices). `dlv-install` fetches them for you. To download
them separately:

```sh
uv run dlv-download                 # fetch every hero
uv run dlv-download --hero haze     # Only download Haze's voice
```

Each voice is about 330 MB. It is a [GPT-SoVITS](https://github.com/bilibili/GPT-SoVITS)
v2ProPlus model, fine-tuned on that hero's voice lines. `--hero` takes the name
the *game's files* use, so `hornet` for Vindicta. I'll maybe work on changing this later, but its a bit cleaner from a dev perspective.

No game audio is included. The mod also needs short clips of each hero for the
voice to imitate, and it takes those from your own copy of Deadlock.


## Training a voice yourself

To train every voice yourself, choose **Train them yourself
on this PC** in the [installer](#install): it leaves the heroes you ticked to
train and starts the training from its last page. It runs in the background and will probably take about 45min-1hr, depending on your GPU.

`data/logs/status.txt` captures all training output and run `uv run dlv-add-hero --stop` to end all training.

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
- **Training needs A LOT of VRAM.** If it stops because the card is full, run
  `uv run dlv-train --hero haze --batch-size 4`, then
  `uv run dlv-add-hero haze --check-only` for the testing part.
- **Listen to it after training.** See the next section for how to listen to voices on a local web UI. Useful if you want to quickly test without launching Deadlock.

The [developer guide](docs/development.md#adding-a-hero) covers each step,
including how to fix mispronounced words.

## Testing and Playing Voices outside Deadlock

There is also a chat page you can launch in your browser, for testing the voices without the
game. Start it from the repository folder:

```sh
uv run dlv-chat
```

Wait until the terminal prints `Ready.`, then open <http://127.0.0.1:8765>.

1. Pick a hero under **Chatting as**. Only heroes whose voice lines you have
   extracted are listed.
2. Type a message and press Enter or click **Speak**.
3. It plays as soon as it is ready. **Play again** repeats it.

Under each message the page shows what was spoken, if shorthand or spelling
was corrected, and whether you heard a synthesised voice or the hero's
original recording (used when the message is a line they say in the game).

To stop it, press Ctrl+C in the terminal. To use another port, run
`uv run dlv-chat --port 9000`.

## How it works

- [Developer guide](docs/development.md): the pipeline, setup from source, adding a hero
- [Hero pages](docs/heroes/): who each hero is and how their voice was set up
- [Research notes](docs/research.md): original research collected when building the project with AI. 

## Credits and legal

This is an unofficial fan project. It is not affiliated with, endorsed by, or
supported by Valve. Deadlock, its characters and its audio belong to Valve.

**The voice actors.** These voices imitate the performances of Deadlock's voice
actors, who had no part in this project and have not endorsed it. Valve has not
published a full cast list, but the community keeps one on the
[Deadlock Wiki](https://deadlock.wiki/Voice_actors). What you hear is
computer-generated, except when a message matches a line the hero says in the
game: then the original recording is played **from your own copy in the game**.

**No Deadlock game audio** is included in this repository or in the voice downloads.

**Built with:**

- [Claude Code](https://claude.com/product/claude-code), helped me write source code and do initial research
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

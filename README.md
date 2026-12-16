<p align="center">
  <img src="docs/images/icon-speaker-blue.png" width="140" alt="A masked head in profile, speaking">
  <img src="docs/images/icon-shouter-blue.png" width="140" alt="A masked head in profile, shouting back">
</p>

# Deadlock Voice Chat

Type a chat message, hear it in your hero's voice.

> Work in progress. This page is an outline; the details are still to come.

## What it does

_To fill in: a few sentences and a demo clip or screenshot._

## Heroes

Every playable hero has a voice, and so do Violet and Baba, who are in the
game's files but not yet playable:

Rat King, Vyper, Drifter, Deadman Danny, The Doorman, Venator, Viscous, Rem,
Lady Geist, Dynamo, Vindicta, Haze, Mina, Wraith, Lash, Abrams, Grey Talon,
Seven, Bebop, McGinnis, Paradox, Infernus, Kelvin, Ivy, Pocket, Holliday,
Mirage, Calico, Shiv, Warden, Mo & Krill, Billy, Paige, Victor, Apollo,
Celeste, Graves, Silver, Solomon, Nurse Harrow, Violet, Baba, Yamato, and
Sinclair, who is two people (Henry and Savannah) and has a voice for each.

How each one was set up, and what is weak about it, is on its
[hero page](docs/heroes/).

## Requirements

_To fill in: operating system, graphics card, Deadlock installed through Steam._

## Install

_To fill in._

## Usage

For now the mod runs outside the game, as a chat page in your browser.

Before the first launch, each hero you want to speak as needs their voice
lines extracted from your copy of Deadlock, and GPT-SoVITS has to be
installed. Both are covered under [Setup](docs/development.md#setup) in the
developer guide.

Start it from the repository folder:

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

With Deadlock closed, from this folder:

```sh
scripts/install.sh
```

It builds a small interface add-on from your own copy of the game, puts it in
the game's addons folder (it says what it changes and asks first), and sets
the voices to start whenever Deadlock starts. After that, chat typed in the
game is spoken in the voice of the hero whose player typed it. Run the same
script again after a Deadlock update or after getting new voices. Details,
and how to take it out again: [docs/in-game.md](docs/in-game.md).

### Settings

The mod's setting is in the game's own settings menu, with the volume
sliders: **Settings → Audio → Volume → Chat Voices (Mod)**. It sets how loud
the hero voices are. A hero says "Voice check" when you let go of the slider,
so you can set it by ear, and the level is remembered.

![The "Chat Voices (Mod)" slider under Volume in Deadlock's audio settings](docs/images/volume-setting.png)

## Voice models

The trained voices are published at
[huggingface.co/the-iron-ryan/deadlock-voice-chat](https://huggingface.co/the-iron-ryan/deadlock-voice-chat)
(14.8 GB for all 45 voices) and are fetched with:

```sh
uv run dlv-download
```

No game audio is included: each hero's voice lines still come from your own
copy of Deadlock. _More to fill in._

## Training a voice yourself

_To fill in._ The steps are in the [developer guide](docs/development.md).

## How it works

- [Developer guide](docs/development.md): the pipeline, setup from source, adding a hero
- [Hero pages](docs/heroes/): who each hero is and how their voice was set up
- [Research notes](docs/research.md): model choice, measurements, open questions

## Credits and legal

_To fill in: not affiliated with Valve; no game audio is included; voice actor credits._

## License

[MIT](LICENSE), for the code in this repository.

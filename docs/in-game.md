# In the game

Status: working in the game for your own messages (2026-12-11, game build
6911). Not yet seen with other players.

What the first runs in the game showed:

| Tried | Result |
|---|---|
| A typed message in the sandbox | Reported with sender, hero ("RAT KING", from the top bar), channel and text, and spoken |
| The same in the hideout | The same; the hero is known there too |
| Two messages in a row | The second is drawn without a name. It is now given the first one's (it was spoken in the fallback voice before the fix) |
| Chat-wheel lines ("Thanks", "Going In", "Headed to Broadway") | Arrive as ping rows, as the layout says, and are left alone |
| "thanks" typed by hand | Spoken: it is a typed message, and the game does not voice those |
| A plain ping (middle click) | Makes no chat row at all |

A sentence took 1.3 to 3.8 s to synthesise with the game running on the same
graphics card.

## Trying it

With Deadlock closed:

```sh
uv run dlv-addon build        # from your copy of the game's chat layout
uv run dlv-addon install      # says what it changes and asks first
uv run dlv-chat --game-hero viper
```

Wait for `Ready.`, start Deadlock, and type in chat (the hideout or the
sandbox will do). The terminal prints a line for every chat row the game
reports and what was done with it:

```
[game] Ryan (VYPER) [ALL] 'well, that could have gone better': queued for Vyper
[game] Sam (HAZE) [ALLIES] 'Headed to York': left alone: a ping-menu line, which the game voices itself
```

- `--game-hero` is the voice used when the sender's hero is not known. Without
  it such messages are not spoken.
- `--volume 0` to `100` sets the loudness.
- `http://127.0.0.1:8765/game/recent` lists the last fifty rows and decisions.
- The first dozen rows of a debug build (the default for now) also record
  which panels each row is made of, never its text, in `data/addon/rows.log`.
  That is what to look at if rows arrive wrongly sorted.
- `uv run dlv-addon status` says what is built and installed, and whether a
  game update has reset `gameinfo.gi`. `uv run dlv-addon remove` takes the
  add-on out.

## What it has to do

- Watch the game's chat everywhere it appears: in a match, in the hideout (the
  lobby) and in the sandbox.
- Speak each message in the voice of the hero whose player typed it, for every
  player, not only you.
- Never speak what the game already speaks. A message from the ping menu
  ("Headed to York", "Need Help!", "Careful") comes with its recorded line;
  saying it again would double it.

## How chat can be read

No chat feed for outside programs is documented for Deadlock. (Whether the
console log written with `-condebug` carries chat was not checked; even if it
does, it would not say which messages are pings.) What the game does have is
the addons folder: a VPK placed in
`game/citadel/addons` can replace one of the game's own interface files, and
the interface is written in Panorama (XML layouts, CSS, JavaScript).

The chat panel is `panorama/layout/chat.xml`. Each chat row it builds has:

| In the row | What it tells us |
|---|---|
| a `SenderName` label and a `ChannelName` label | who spoke, and whether to all or to allies |
| contents of class `Text` or of class `Ping` | typed text, or a ping-menu message. They are built from different templates, so pings are told apart by structure, not by their wording |
| classes `IsSelf`, `IsEnemy`, `Expired` on the row; `SenderLocalClient` for system lines | whose message it is, and which rows are not a player at all |

A script added to that layout can read the rows as they arrive. Scripts in
the game cannot open files or sockets (`$.AsyncWebRequest` exists and does
nothing), but an `Image` panel will fetch a URL from `127.0.0.1`. That is the
way out: each new message is sent as the query string of an image request to
a small server on this machine, which synthesises it and plays it.

The hero behind a name comes from the top bar, which pairs a `PlayerName`
label with a `HeroName` label for each player.

All of this is taken from an existing open-source chat mod, which documents
the layout, the limits of the script interface and the image-request trick,
and reports its panel working in the hideout and in the sandbox:
[zerogenkei-max/DeadLock-Chat-Mod](https://github.com/zerogenkei-max/DeadLock-Chat-Mod)
(MIT), `research/RESEARCH.md`. It also carries its own packer for compiled
Panorama files and single-file VPKs, which matters because Valve ships no
build tools for Deadlock.

The ping menu's own wording is in the game's text files
(`citadel_chatwheel_message_*` in
`resource/localization/citadel_main/citadel_main_english.txt`), a second check
should a ping ever arrive as ordinary text.

## The pieces

1. **The add-on** (`addon/`, built by `addon.py`): `chat.xml` as your game
   ships it, plus one script. Every fifth of a second the script looks for
   rows it has not seen and reports each one to the local server: what kind
   of row it is (typed, ping, the game's own), the sender, the sender's hero
   from the top bar, the channel and the text. What is already in the chat
   when the panel loads is not reported. It is built on your machine from
   your game's layout, so no game file ships with this project, and a
   changed layout stops the build.
2. **The listener** (`game.py`, `GET /game/chat.png` in `server.py`): sorts
   the reports. Typed messages from a hero with a voice are queued; ping-menu
   lines and the game's own lines are left alone; a row reported twice (the
   chat panel can exist twice) counts once. The add-on carries a token made
   at build time, so a web page open in your browser cannot make it speak.
3. **Playback**: one voice at a time through `ffplay`. At most four messages
   wait; a fifth pushes out the oldest, and one that has waited twelve
   seconds is dropped.
4. **Install and removal** (`dlv-addon`): the VPK goes into the addons folder
   under the first free `pakNN_dir.vpk` name, and `gameinfo.gi` gets the five
   search-path lines mods need (the original is kept in `data/addon/`).
   Removal undoes both. The addons folder cannot simply be listed first: the
   game takes its first `Game` path as the place for settings unless `Mod`
   and `Write` say otherwise, and then fails at start with "Unable to read
   default keybinding configuration".

Tests: `node --test tests/` runs the script against fake game panels, and
`uv run python -m unittest discover tests` covers the listener's decisions.
The packer's output is byte for byte what the reference mod's packer writes
for the same input, and Source 2 Viewer reads the built VPK back.

Measured outside the game: a two-sentence message took 3.8 s to synthesise.
Each change of speaker also reloads a voice's weights, which this has not
been timed for.

## Risks and unknowns

- **It is an unofficial interface mod.** There is no injection, no reading of
  the game's memory and no network inspection, and add-ons of this kind are
  in wide use, but Valve has not approved them and could change its mind.
- **One mod per file.** Any other mod that replaces `chat.xml` (a chat
  restyler, for example) conflicts with this one.
- **A game update can change the chat layout.** The add-on should record which
  version of the file it was built from and refuse to install over a
  different one.
- **Not yet checked in the game:** other players' messages, and so whether
  their heroes are read correctly, whether enemies' and allies' rows look
  the same, and all-chat (only you, in the hideout and the sandbox, so far);
  a message near the 300-character limit; a real match from start to end.
- **Only you hear it.** Playback is local. Feeding it into voice chat so that
  other players hear it is a separate question and is not planned here.

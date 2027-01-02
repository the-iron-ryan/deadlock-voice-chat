# In the game

Status: working in the game for your own messages (game build 6911). Not yet
seen with other players. A message is heard a quarter of a second to a second
after it appears, sentences with commas up to two; see
[How soon it is heard](#how-soon-it-is-heard).

Seen in the sandbox and in the hideout:

- A typed message is reported with sender, hero ("RAT KING", from the top
  bar), channel and text, and spoken. "thanks" typed by hand is spoken too.
- The second of two messages in a row is drawn without a name, and is given
  the first one's.
- Chat-wheel lines ("Thanks", "Going In", "Headed to Broadway") arrive as
  ping rows and are left alone. A plain ping (middle click) makes no chat row.

## What it has to do

- Watch the game's chat in a match, in the hideout (the lobby) and in the
  sandbox.
- Speak each message in the voice of the hero whose player typed it, for every
  player.
- Never speak what the game already speaks: a ping-menu message ("Headed to
  York", "Need Help!") comes with its recorded line.
- Bleep the words the chat has starred out, with the first and last sounds of
  the swear left standing ([how](development.md#starred-out-words)).

## Installing and updating

With Deadlock closed:

```sh
./install.sh            # Linux; on Windows: install.bat, or DeadlockVoiceChatSetup.exe
```

The installer's pages show what was found on the PC and ask which heroes'
voices to download (or to
[train here](#training-the-voices-in-place-of-downloading-them)) and how many
voices to keep loaded, then show a review before anything is changed. `--gui`
opens the same pages as a window, which is what `DeadlockVoiceChatSetup.exe`
does. Both only collect the choices and then run the plain installer, which
can be run by itself:

```sh
uv run dlv-install --yes --game-hero viper      # everything, asking nothing
uv run dlv-install --yes --hero haze --hero bebop --quality low --no-addon
uv run dlv-install --yes --train --start-training   # train the voices here, download none
scripts/update.sh                               # again, with the choices made before
```

Run `scripts/update.sh` (`scripts\update.bat` on Windows) after a Deadlock
update, after `git pull`, after training a voice or changing `heroes.yaml`.
It skips what is done already, and refuses where nothing was installed yet,
so it is never the first to download voices or touch the game's folder.

`data/addon/install.json` remembers the heroes chosen, whether the add-on and
the autostart were wanted, and whether voices are downloaded or trained here.
"All heroes" is remembered as such, so a hero added later comes along.
Unticking a hero whose voice is installed deletes nothing.

| Step | What | By hand |
|---|---|---|
| The speech engine | GPT-SoVITS, the PyTorch build for your graphics card, and the base models | `uv run dlv-setup` |
| The voices | Downloaded if any are missing or from an older release, after asking. Voices you trained yourself are left alone | `uv run dlv-download` |
| The heroes' lines | Extracted from your own copy of the game | `uv run dlv-extract --hero <codename>` |
| The add-on | Built from your game's own chat layout and copied into `game/citadel/addons`. The first time it says what it changes and asks. Skipped while the game is running, which reads these files only at start | `uv run dlv-addon build`, `uv run dlv-addon install` |
| Starting with the game | A watcher that starts when you log in (a systemd service of your user account on Linux, a start-up program on Windows). It starts the voices when the Deadlock process appears and stops them, freeing the video card, about 20 seconds after the game has closed. Every run of `dlv-install` restarts it, which is how new code and new voices come into use | `uv run dlv-autostart install`, `status`, `remove` |

- Once installed there is nothing to start: the voices are ready about 20
  seconds after Deadlock launches.
- A game update resets `gameinfo.gi`, which switches the add-on off;
  `uv run dlv-install` puts it back.
- The voices are not started while a voice is being trained or measured on
  the same machine (`dlv-train`, `dlv-eval`): both need the video card, and
  the training job is the one that would fail. `uv run dlv-autostart status`
  says when that is the case.
- On Windows the watcher keeps some of the project's files open. If an update
  stops with "Access is denied", run `uv run --no-sync dlv-autostart remove`,
  then `uv run dlv-install` again.
- Logs: the watcher's are in `journalctl --user -u deadlock-voice` on Linux
  and `data/logs/watcher.log` on Windows; what the voice server heard and
  said is in `data/logs/game_server.log`.

### Training the voices in place of downloading them

The Voices page offers "Train them yourself on this PC" (`--train`;
`--download` goes back). It warns first:

- Training all voices takes about a day; for fewer voices no time is given.
- A graphics card with 16 GB of video memory or more is recommended.
- About 2 GB of disk space a voice beside the hero's lines, so about 115 GB
  for a first install with all 45, against 37 GB when they are downloaded.

With it chosen the installer downloads no voice, extracts the lines of the
heroes to be trained, and installs everything else as usual. Only chosen
heroes that have no voice are trained: a voice that is here already,
downloaded or trained, is never trained over.

The training is `uv run dlv-add-hero <codenames> --background`
([development.md](development.md#adding-a-hero)). It starts only when asked
for: the **Start training** button on the wizard's last page, a yes to the
plain installer's question, or `--start-training`. `--yes` alone does not
start it. It carries on after the installer is closed, with the machine kept
awake, and is refused while Deadlock is running or another voice is being
trained.

- Progress: `data/logs/status.txt`, a line when each step of each hero starts
  and ends.
- To stop: `uv run dlv-add-hero --stop`, or restart the PC. The hero it was
  on is trained again from the start next time.
- To carry on: run the installer again. Finished heroes are skipped, and the
  last page offers the rest.
- While it runs the game's chat is not spoken. Afterwards the trained heroes
  are spoken the next time the game is played, with nothing to install again.

### Running the server by hand

On Linux without systemd, or with `--no-autostart`, start the server before
the game:

```sh
uv run dlv-chat --game-hero viper
```

Wait for `Ready.`, start Deadlock, and type in chat. The server prints a line
for every chat row the game reports and what was done with it:

```
[game] Ryan (VYPER) [ALL] 'well, that could have gone better': queued for Vyper
[game] Sam (HAZE) [ALLIES] 'Headed to York': left alone: a ping-menu line, which the game voices itself
```

- `--game-hero` is the voice used when the sender's hero is not known. Without
  it such messages are not spoken.
- `--volume 0` to `100` sets the loudness. It is the same setting as the
  in-game slider ([How loud](#how-loud)) and is remembered.
- `--quality high` holds the voices in full precision and `--quality low` in
  half precision, which takes a little over half the video memory for each
  voice. Either way up to twelve voices, a full match, are kept on the
  graphics card, and fewer when the card is short of room. Half precision is
  only used on the RX 7000 series; on other cards `low` holds six voices in
  full precision instead, which take about as much. Without the option the server asks which card is in use each time it
  starts (high from 20 GB of memory), so a PC used with two cards in turn
  gets each card's setting. The installer saves `auto`, which means the
  same, when its recommended line is kept.
- Sinclair is two people, Henry and Savannah, each with a voice. Each of
  Sinclair's messages is spoken whole in one of the two, picked at random.
  The chat page lists them separately.
- `http://127.0.0.1:8765/game/recent` lists the last fifty rows and decisions.
- A debug build of the add-on (the default for now) records which panels each
  of the first dozen rows is made of, never its text, in
  `data/addon/rows.log`. Look there if rows arrive wrongly sorted.
- `uv run dlv-addon status` says what is built and installed, and whether a
  game update has reset `gameinfo.gi`. `uv run dlv-addon remove` takes the
  add-on out.

## While the voices start

Chat typed before the voices have started is not spoken. Until they have, the
chat panel says so under the chat lines: "Voice chat starting 40%", then
"Voice chat ready" in green, which blinks and fades away. Nothing is shown if
the voices are up already.

The voice server answers while the speech engine is still loading. A script in
the chat panel (`dlv_status.vts`) asks it once a second, and the answer is the
percentage of the engine's start-up steps that are done (`boot_steps` in
`voice.yaml`, read from the engine's log).

## How loud

In the game: **Settings → Audio → Volume → Chat Voices (Mod)**, the last of the
volume sliders. Moving it changes the loudness at once, and when it comes to
rest a hero says "Voice check" at the new level. It starts at 50%.

The level is kept by the voice server (`data/addon/volume`), not by the game,
so it outlasts game updates and a rebuilt add-on. `uv run dlv-install
--volume 60` and `dlv-chat --volume 60` set the same value, and the slider
shows it the next time the menu is opened (within a few seconds if it is open
already).

How it is done:

- The slider is the game's own slider control, added to the settings menu's
  layout when the add-on is built. It is tied to none of the game's settings;
  the control works without a console variable behind it.
- A script in the menu (`dlv_settings.vts`) watches it. A change counts only
  while the pointer is on the row, it is being dragged, or a number is being
  typed beside it; anything else that moves it is put back.
- A change is reported to the local server with an image request, as chat is.
  The server answers with a picture whose width is the level (16 pixels for
  0, 4 more for each step), which the script reads off the panel showing it.
  The slider learns the level that way when the menu opens; a change not
  heard back is sent again.
- A fully transparent panel is not laid out at all, so its size reads 0. The
  reply picture is clear pixels in a panel left faintly opaque.
- If the settings menu is not laid out as expected (a game update), the
  add-on is built without the slider and says so; chat is spoken as before.

Seen in the game (build 6913, 3840x2160, interface scale 2): the row is drawn
like the game's own; a click and a drag reach the server; the menu opens with
the slider at the level the server holds, not the one the add-on was built
with; and it follows a change made outside the game while the menu is open.

Not checked: typing a number in the box beside the slider (covered only by
the script's tests against fake panels), other screen sizes, and whether the
"Voice check" is at the right level to judge by (it has been measured, not heard).
Not tried: `$.AsyncWebRequest`, which is in the game's script interface and
might make all this simpler.

## How chat can be read

No chat feed for outside programs is documented for Deadlock. Whether the
`-condebug` console log carries chat was not checked; even if it does, it
would not say which messages are pings. What the game does have is the addons
folder: a VPK placed in `game/citadel/addons` can replace one of the game's
own interface files, which are written in Panorama (XML layouts, CSS,
JavaScript).

The chat panel is `panorama/layout/chat.xml`. Each chat row it builds has:

| In the row | What it tells us |
|---|---|
| a `SenderName` label and a `ChannelName` label | who spoke, and whether to all or to allies |
| contents of class `Text` or of class `Ping` | typed text, or a ping-menu message. They are built from different templates, so pings are told apart by structure, not by their wording |
| classes `IsSelf`, `IsEnemy`, `Expired` on the row; `SenderLocalClient` for system lines | whose message it is, and which rows are not a player at all |

- A script added to that layout can read the rows as they arrive. Scripts in
  the game cannot open files or sockets (`$.AsyncWebRequest` exists and does
  nothing), but an `Image` panel will fetch a URL from `127.0.0.1`. Each new
  message is therefore sent as the query string of an image request to a
  small server on this machine, which synthesises and plays it.
- The hero behind a name comes from the top bar, which pairs a `PlayerName`
  label with a `HeroName` label for each player.
- The ping menu's own wording is in the game's text files
  (`citadel_chatwheel_message_*` in
  `resource/localization/citadel_main/citadel_main_english.txt`), a second
  check should a ping ever arrive as ordinary text.

All of this is taken from an open-source chat mod,
[zerogenkei-max/DeadLock-Chat-Mod](https://github.com/zerogenkei-max/DeadLock-Chat-Mod)
(MIT), `research/RESEARCH.md`, which documents the layout, the limits of the
script interface and the image-request trick, and reports its panel working
in the hideout and the sandbox. It also carries its own packer for compiled
Panorama files and single-file VPKs, which matters because Valve ships no
build tools for Deadlock.

## The pieces

1. **The add-on** (`addon/`, built by `addon.py`): `chat.xml` as your game
   ships it plus one script, and the settings menu plus one slider
   ([How loud](#how-loud)). Every tenth of a second the script reports each
   row it has not seen to the local server: its kind (typed, ping, the game's
   own), the sender, the sender's hero from the top bar, the channel and the
   text. What is already in the chat when the panel loads is not reported.
   It also reports which heroes the top bar shows, once that has stopped
   changing. It is built on your machine from your game's layout, so no game
   file ships with this project, and a changed layout stops the build.
2. **The listener** (`game.py`, `GET /game/chat.png` in `server.py`): typed
   messages from a hero with a voice are queued; ping-menu lines and the
   game's own lines are left alone; a row reported twice (the chat panel can
   exist twice) counts once. The add-on carries a token made at build time,
   so a web page open in your browser cannot make it speak.
3. **Voices** (`gsv.py`, `scripts/gsv_api.py`): the heroes the add-on reports
   in the match have their voices loaded onto the graphics card before anyone
   types, and kept there.
4. **Playback** (`game.py`): one message at a time, through an `ffplay` that
   is kept running. A message is played a sentence at a time, each as soon as
   it is made, and the next message is made while this one plays. At most
   four messages wait; a fifth pushes out the oldest, and one that has waited
   twelve seconds is dropped.
5. **Install and removal** (`dlv-addon`): the VPK goes into the addons folder
   under the first free `pakNN_dir.vpk` name, and `gameinfo.gi` gets the five
   search-path lines mods need (the original is kept in `data/addon/`).
   Removal undoes both. The addons folder cannot simply be listed first: the
   game takes its first `Game` path as the place for settings unless `Mod`
   and `Write` say otherwise, and then fails at start with "Unable to read
   default keybinding configuration".

Tests: `node --test "tests/*.test.js"` runs both scripts against fake game
panels, and `uv run python -m unittest discover tests` covers the listener's
decisions, the order and spacing of what is played, and which voices are kept
on the card. The packer's output is byte for byte what the reference mod's
packer writes for the same input, and Source 2 Viewer reads the built VPK
back.

## How soon it is heard

Measured on one machine (RX 7900 XTX, Ryzen 9 7940HS), from a chat row
reaching the server to the first sound.

| A message that is | Before | Now, card otherwise idle | Now, with the game running |
|---|---|---|---|
| one sentence, from the hero who spoke last | 0.7 to 1.0 s | 0.2 to 0.8 s | 0.3 to 1.2 s |
| one sentence, from another hero in the match | 1.6 to 1.8 s | the same | the same |
| a hero's first message of the session | about 3 s | the same | the same |
| three short sentences | 1.9 s | 0.3 s | 0.3 s |
| a sentence with commas (ten of the heroes make three takes of it) | about twice a plain one | 0.7 to 1.0 s | 0.7 to 2.0 s |
| a line the hero says in the game, replayed | 0.1 s | 0.1 s | 0.1 s |

- "Before" is with the card otherwise idle, and includes a tenth of a second
  for the player that was started for each message (60 to 100 ms, measured on
  a player started the same way). With the game running, a message used to
  take 1.3 to 3.8 s.
- The idle column is sound measured as it left the machine, for twelve
  messages from nine heroes after the server had been told of a twelve-hero
  match.
- The last column is the server's own reckoning for eighteen messages in the
  hideout, six typed in the game and twelve reported in the add-on's place,
  with the game drawing about 300 frames a second at 3840x2160 and using 86%
  of the card. A capped frame rate should bring it towards the idle column;
  that has not been measured. Nor has a real match.
- A hero who is not in the match the add-on reported (or anyone, in a version
  of the game where that report fails) takes 1.1 to 1.4 s for a first
  sentence, most of it reading the weights from disk.

What makes the difference:

- **Voices stay on the card.** GPT-SoVITS's own server holds one voice and
  reads the next from disk at every change of speaker, 0.9 s. Ours
  (`scripts/gsv_api.py`) keeps each one it has loaded, and a change of
  speaker is a swap of under two milliseconds. What it works out about a
  reference clip (0.05 to 0.23 s) is kept for every clip too, not only the
  last one.
- **The match is made ready ahead.** When the add-on says who is in the
  match, each hero's weights are loaded and their three mood clips worked
  out in the background: 1.8 s a hero with the card idle, 2.9 s with the game
  running. A message that arrives meanwhile waits for one step of that at
  most.
- **Sentences are played as they are made.** The first sentence of a message
  starts while the second is being synthesised, with the hero's own pause
  between them. Rem is the exception: his sentences are laid over each
  other's echo, so a stretch of his is made whole.
- **Takes of a comma sentence are made together.** The extra takes that pick
  out a pause at each comma were made one after another, as needed: twice the
  time on average, three times at worst. As one batch, three takes cost
  1.09 s where one costs 0.77 s.
- **Tidying up waits.** GPT-SoVITS ends every request with a full garbage
  collection and returns its spare video memory before it answers: 0.27 s on
  every sentence. That now happens after four seconds without a request.
- **The player is already running.** Starting `ffplay` for each message cost
  60 to 100 ms before the first sound; one that is kept running takes about
  15 ms.
- **Smaller things.** The spelling pass loaded its English dictionary once
  per hero (1.2 s on each hero's first message; now once at start), and the
  add-on looks at the chat ten times a second, not five.

The speech itself is unchanged. The same request with the same seed gives the
same samples as GPT-SoVITS's own server, to within one step of 16-bit audio,
and Vyper measures as she did (`dlv-eval`: similarity 0.758 against 0.757,
comma pause 0.24 s both times, pace 14.9 letters a second both times, 5 of 28
commas missed against 6).

Two more faults are caught. A take that stops after a word or two (4 of 800
takes of long sentences with two commas; 2 of 5,900 stored one-sentence test
takes) is thrown out like one that runs away, and a runaway take is cut off
instead of being synthesised to its end.

### What is left

- **The prosody half sets the pace.** It writes 25 tokens for a second of
  speech and manages about 150 a second on this card, so a three-second
  sentence takes half a second before any sound exists. It is held back by
  the cost of starting thousands of small steps on the card, not by the
  card's speed: the same model on the processor manages 37 to 44 tokens a
  second. The speed-ups GPT-SoVITS ships for this (CUDA graphs, flash
  attention) are for NVIDIA cards only, and off there too: no voice has been
  measured on them ([research.md](research.md), section 14).
- **The game shares the card.** Uncapped, it roughly doubles some times
  above.
- **Not tried:** GPT-SoVITS's streaming mode, which hands over sound while a
  sentence is still being made (the checks on a take's pauses and length need
  the whole take); and keeping what has been said before, so that a repeated
  "nice" or "ty" is played at once.

### Video memory

Measured on the same machine, a 24 GiB card:

| | GiB |
|---|---|
| The synthesis server with one voice | 2.0 |
| Each further voice | 0.77 |
| A full match, twelve voices | 10.6 |
| At its peak, while speaking: one voice, two, three, four | 2.3, 3.2, 4.0, 4.7 |
| Deadlock at 3840x2160 in the hideout (3.7 at the title screen) | 6.8 |
| The desktop and other programs | 1.8 |
| Twelve voices, the game and the desktop together, as measured | 19.1 |

- A match will take the game more than the hideout does; that was not
  measured. Every hero has a voice, so a full match loads twelve, or thirteen
  when Sinclair is in it (two voices).
- Before these changes the server took 3.9 GiB with one voice and 0.93 GiB
  for each further one, which would have been 14 GiB for twelve. The
  difference is a model that is only needed for Chinese text (1.2 GiB, now
  kept off the card) and the parts of each voice that only training uses.
- The card is never filled on purpose. A voice is loaded only while that
  leaves 1.5 GiB free; past that, or past twelve voices, the voice used longest
  ago gives way to the new one. If the game later grows to within 0.75 GiB of
  the card's limit, voices are let go, oldest first, as messages arrive. How
  full the card is comes from the driver, AMD's or NVIDIA's.
- A voice that is let go is parked in the computer's own memory
  (`server.ram_voices` in `engine.yaml`, twelve at most) and copied back when
  its hero speaks, unless that would leave the computer less than
  `server.ram_floor_gib` free. Only a voice that was forgotten costs its
  second of loading from disk again. Measured with one voice on a 24 GiB
  card and six heroes speaking in turn, the game closed: a change of voice
  took 0.59 s parked against 1.41 s from disk (median; 2 of 18 parked changes
  took over 2 s), and the same line came out the same, sample for sample. A
  parked voice takes about 0.6 GiB of the computer's memory.
- In half precision (`--quality low`, RX 7000 series) PyTorch holds 4.9 GiB
  for twelve voices against 8.0 GiB in full precision, 1.2 against 1.5 GiB
  for one, and a line took 0.49 s against 0.55 s (median, twelve voices held,
  24 GiB card, the game closed). A speech recogniser got 36.3% of the words
  of 91 real chat lines wrong in six voices against 36.1% in full precision,
  and no take failed or was silent. The takes for a seed are not the ones
  full precision writes. Not listened to, and not tried on an 8 GB card.
- That is what makes a small card possible. With one voice loaded the server
  peaks at 2.3 GiB, or 2.6 GiB while one voice takes over from another, and
  every hero still speaks: loading a voice took 1.2 to 1.7 s without the game
  running. On an 8 GB card that leaves about 5.5 GiB for the game and the
  desktop. Not tried yet, and players report that the game's own use climbs
  during a match.

## Risks and unknowns

- **It is an unofficial interface mod.** There is no injection, no reading of
  the game's memory and no network inspection, and add-ons of this kind are
  in wide use, but Valve has not approved them and could change its mind.
- **One mod per file.** Any other mod that replaces `chat.xml` (a chat
  restyler, for example) or the settings menu's layout (`popup_settings.xml`)
  conflicts with this one.
- **The settings menu is replaced by a copy of itself plus one row.** The copy
  is taken from your game when the add-on is built, and a game update switches
  the add-on off until `dlv-install` is run again, so a stale copy should not
  hide a setting Valve adds. That has not been seen happen yet.
- **A game update can change the chat layout.** The add-on should record which
  version of the file it was built from and refuse to install over a
  different one.
- **Not yet checked in the game:** other players' messages, and so whether
  their heroes are read correctly, whether enemies' and allies' rows look the
  same, and all-chat (only you, in the hideout and the sandbox, so far); a
  message near the 300-character limit; a real match from start to end.
- **Only you hear it.** Playback is local. Feeding it into voice chat so that
  other players hear it is a separate question and is not planned here.

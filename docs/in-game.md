# In the game

Status: design notes. Nothing here is built yet.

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

1. **The add-on**: `chat.xml` as the game ships it, plus one script. Every
   fifth of a second it looks for rows it has not seen, skips pings, system
   lines and expired history, and sends sender, hero, channel and text to the
   local server.
2. **The listener**: an endpoint on the existing local server
   (`dlv-chat`, port 8765) that takes those requests, maps the hero's display
   name to a codename, drops duplicates, and queues the message.
3. **Playback**: the server plays the result on this machine's sound output.
   One voice at a time, with a short queue and a limit on how stale a message
   may be before it is dropped.
4. **Install and removal**: copy the VPK into the addons folder and make sure
   `gameinfo.gi` lists the addons search paths (a game update resets that
   file); remove both to uninstall.

## Risks and unknowns

- **It is an unofficial interface mod.** There is no injection, no reading of
  the game's memory and no network inspection, and add-ons of this kind are
  in wide use, but Valve has not approved them and could change its mind.
- **One mod per file.** Any other mod that replaces `chat.xml` (a chat
  restyler, for example) conflicts with this one.
- **A game update can change the chat layout.** The add-on should record which
  version of the file it was built from and refuse to install over a
  different one.
- **Not yet checked in the game:** that an image request can carry a few
  hundred characters of text; other players' messages (the reference mod's
  author had only their own to test with); what the top bar shows in the
  hideout, where there is no match; whether a hero is known for a player who
  has not picked one.
- **Only you hear it.** Playback is local. Feeding it into voice chat so that
  other players hear it is a separate question and is not planned here.

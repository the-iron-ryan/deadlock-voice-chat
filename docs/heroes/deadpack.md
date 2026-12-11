# Deadman Danny (`deadpack`)

Voice actor: not credited (the same actor voices the Soul Urn, which says
Danny has "the voice of a golden god"). Sources: deadlock.wiki pages *Deadman
Danny*, *Deadman Danny/Lore* and *Deadman Danny/Quotes*, the game's subtitle
file and hero biography, and measurement of his 1,776 subtitled recordings
(52 minutes).

## Who he is

A living skeleton who works for Fairfax Industries as product tester, safety
specialist and salesman. He is in the ritual to demonstrate the Chimera Mark
1, a prototype jetpack built by McGinnis ("Maggie") that runs on refined soul
extract and tends to overheat. He has been "shot, stabbed, impaled,
defenestrated, blown up, atomized, and decapitated" for the company and
regards all of it as research. A company man: Maximilian Fairfax "made him
the man he is today", and there is no such thing as bad publicity.

## How he talks

- **Tone**: a showman giving a product demonstration. Bright, loud,
  relentless; he stays upbeat while dying, and is the only hero whose death
  lines are full sentences. Other heroes find him long-winded.
- **Pace**: patter. The fastest talker of the cast so far at 16.9 letters
  per second, with the shortest full stop: 0.22 s (Rat King 0.59 s). He
  barely breathes between sentences.
- **Accent**: none noted by the wiki; a mid-century American announcer's
  delivery.

## Catch phrases and signature words

He has more catch phrases than anyone, all of them sales copy. Counted
against the rest of the cast: **"the Chimera Mark 1"** (68 lines mention the
Chimera; nobody else says it more than once), **"At Fairfax Industries
we..."**, **"...has never been easier"**, **"as you can see"**, **"thanks to
the Chimera"**, **"demonstration"**, **"products"**, **"helluva"**,
**"Maggie"**, **"Maximilian Fairfax"**, **"Strix"**, **"folks"**, **"sir"**.
The wiki's pick: "I will soar like an angel before crashing down like the
Morningstar!"

Typing one of his recorded lines plays the recording.

Pronunciations fixed for his lines: the subtitles write "Chimera **Mk** 1",
which he says as "Mark" (checked in the recordings); `Maximillan` (a
misspelling of Maximilian in one subtitle), `Valkyries`, `flamethrower`,
`lycanthropy`, `courtesan`, `sandalwood`, `vermicide`, `unkillable`,
`wonderous`, `stiches`, `quax` (his "je ne sais quoi"), `Ixian`. "Chimera",
"Strix", "Fairfax" and "jetpack" were already read correctly.

## What that became in the mod
| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `deadpack_kill_artist_02`: "Combat isn't for you Violet, consider an internship at Fairfax Industries" | The pitch at conversational level: he has just killed someone and is recruiting her. The best overall of the eleven calm clips auditioned: his real pace (16.8 letters per second against 16.9), no glitches in ten takes, and as high as any for sounding like him (0.84; his real clips score 0.86). |
| `!` | `deadpack_upgrade_power5_06`: "At Fairfax Industries we redefine what's safe every day!" | His slogan opener, at the level of his usual exclamation. The audition's own pick for this slot, "Satisfying, and effective! Don't wait buy yours today!", came out as loud as the shout (+0.89 against +1.06), so "!!" added almost nothing. |
| `!!` / ALL CAPS | `deadpack_use_power6_05`: "You can hold the future of warfare in your very hands!" | The most forceful result of the twelve loud clips and pairs tried. |
| Pause between sentences | 0.05 s inserted | The minimum. The sentences' own edges already give 0.24 s; his real full stop is 0.22 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero deadpack`), against the same
measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.24 s | 0.06 s |
| Silence at a full stop | 0.24 s | 0.22 s |
| Commas that came out under 0.1 s | 4 of 28 | |
| Arousal of "." lines | -0.16 | -0.33 |
| Arousal of "!" lines | +0.64 | +0.73 |
| Arousal of "!!" / CAPS lines | +1.06 | +2.37 (his most forceful) |
| "!" more forceful than the same words with "." | 22 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.804 | 0.863 (Rat King scores 0.545 against him) |
| Words a speech recogniser got wrong | 1% | |

A comma and a full stop come out the same length. In his recordings a comma
is no pause at all (0.06 s), so a typed comma is the stronger of the two
controls here: it makes him stop where the real Danny would not. All four
swallowed commas are in the list "Billy, Haze, Abrams,".

His plain lines sit a little above his real ones (-0.16 against -0.33). A
recogniser transcribing them writes most with an exclamation mark, which is
fair to the character: he has no flat register.

## Not verified

Nobody has listened to this voice yet. The shout stops well short of his
loudest real lines (+1.06 against +2.37, and against +1.34 for the top tenth
of his exclamations): "!!" is a step up from "!", not a scream. Three of
twenty full stops came out under 0.2 s, which at his pace may read as no
pause.

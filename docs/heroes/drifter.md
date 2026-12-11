# Drifter (`drifter`)

Voice actor: Matt Mercer. Sources: deadlock.wiki pages *Drifter*,
*Drifter/Lore* and *Drifter/Quotes*, the game's subtitle file, and
measurement of his 1,461 subtitled recordings (52 minutes).

## Who he is

An ancient, nameless vampire who still calls the city New Amsterdam. He has
no use for vampire society or its titles and is in the ritual for the
carnage; the Patrons' wish is "just a bonus". He plays with his victims,
kills the people they love first, and steals their coats. He can be
perfectly civil when it lowers someone's guard, and is better read than he
lets on. Most of the cast hate or fear him. Fire is the one thing that
worries him.

## How he talks

- **Accent**: Cajun, from Louisiana (wiki). Dropped g's are written into his
  subtitles: lookin', huntin', killin', complainin'.
- **Tone**: a low, unhurried drawl; amused menace; relish. He threatens
  politely and enjoys the sentence while he says it.
- **Pace**: deliberate. He runs words together inside a phrase (0.06 s
  between words, commas mostly not pauses) and then stops for a long time:
  0.78 s at a full stop, the longest pause of any hero so far (Rat King
  0.59 s, Vyper 0.32 s).
- **Range**: narrow. He never raises his voice for longer than a bark: none
  of his lines over three seconds is as much as one standard deviation
  above his average, and his 21 loudest last about a second and a half.

## Catch phrases and signature words

Counted against the rest of the cast: **"can't wait"** ("I can't wait to..."),
**"never had a chance"**, **"gonna be fun"**, **"I love it when..."**,
**"darkness"**, **"victim"**, **"rip ... apart"**, **"scared"**, **"ain't"**.
The wiki's pick: "If I find someone on their own, God himself couldn't save
'em."

Typing one of his recorded lines plays the recording, for example
`First comes the darkness. Then comes the terror.` or
`They're gonna cry. They're gonna beg. They're gonna scream.`

Words that needed a pronunciation fixed for his lines: `slicin`, `puttin`,
`woulda`, `wife'll`, `falderal`, `unimitable`, `Pachelbel`.

## What that became in the mod
| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `drifter_match_start_werewolf_drifter_convo02_02`: "The satisfaction of a job well done." | The amused, unhurried drawl he uses most. Best of twelve calm clips auditioned: his level and pace, a comma that is a real pause, no glitches, and among the closest to his real voice (0.82; his real clips score 0.80 against each other). The first choice, "First comes the darkness. Then comes the terror.", sounded less like him (0.76). |
| `!` | `drifter_use_power2_03` + `drifter_ally_chessmaster_killed_in_lane_01`, joined: "Let's see what your insides look like! They took out the Chess player!" | Nothing loud of his lasts three seconds, so two barks are joined. Lands on the level of his real exclamations (+0.82 against +0.72). |
| `!!` / ALL CAPS | `drifter_upgrade_power1_01` + `drifter_desperation_power3_04`, joined: "I can't wait to rip their lungs out! I won't stop until they're dead!" | His catch phrase at full snarl. Of four shouts measured in full, this and one other were the only ones louder than the "!" clip, and it kept more of his voice than the other. |
| Pause between sentences | 0.52 s inserted | Gives 0.80 s between sentences; his own full stop is 0.78 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero drifter`), against the same
measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.19 s | 0.08 s |
| Silence at a full stop | 0.80 s | 0.78 s |
| Commas that came out under 0.1 s | 10 of 28 | |
| Arousal of "." lines | -0.21 | -0.30 |
| Arousal of "!" lines | +0.82 | +0.72 |
| Arousal of "!!" / CAPS lines | +1.03 | +2.62 (his most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.744 | 0.802 (Rat King scores 0.612 against him) |
| Words a speech recogniser got wrong | 10% | |

His commas are the weakest of any hero so far: a typed comma is either a
clear pause or nothing, and more than a third are nothing (seven of the ten
in the list "Billy, Haze, Abrams,", three in "Listen, crumbum,"). That is
his own habit showing through; in the recordings he runs through commas and
saves the pause for the full stop. A lower sampling temperature was tried
and made it worse (13 and 14 of 28).

The louder he gets, the less the similarity score recognises him: 0.78 on
plain lines, 0.71 on "!", 0.65 on "!!". Part of that is real, his own
shouts score 0.73 where his calm lines score 0.82, because a snarl is a
different sound from a drawl. The rest is the model. A reference that
produced a much louder shout (+2.3) was rejected because it scored 0.54,
below what a different hero scores.

## Not verified

Nobody has listened to this voice yet. Whether the Cajun accent came through
is not something these figures can say. "!!" is a modest step above "!"
(+1.03 against +0.82) and far from his real loudest, and it is the setting
most likely to sound unlike him.

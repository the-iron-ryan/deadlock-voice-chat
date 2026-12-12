# Grey Talon (`orion`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages *Grey
Talon*, *Grey Talon/Lore* and *Grey Talon/Quotes*, the game's subtitle file
and hero biography, and measurement of his 1,772 subtitled recordings (48
minutes).

## Who he is

Wesley Grey Talon, a founding member of the Baxter Society, who "spent close
to 40 years hunting monsters that preyed on man" before he laid down his bow
to make up for lost time with his family. The game's biography: he doted on
his grandkids, cooked dinner for the whole family every Wednesday, "He was
happy. Then he got the call." His son's house burned with the family in it,
and he does not believe it was an accident. The wiki calls him a good man
consumed by rage and despair: wise, stoic, hardened, in mourning, sparing with
words, and not cruel. His owl is called Rohan.

## How he talks

- **Tone**: low and grave. Short sentences with long silences between them: "I
  will find their trail. and I will end them.", "My revenge isn't denied. it's
  just deferred." When he speaks of his family the sentences break ("My son.
  My daughter in law. My. my. grandkids.").
- **Accent**: none noted by the wiki.
- **Pace**: 16.5 letters per second, with 0.06 s at a comma and 0.90 s at a
  full stop. His full stop is the longest of the cast.
- **Range**: his usual exclamation is +0.80, the top tenth are at +1.78 and
  the most forceful line is +2.90. He has no long forceful line at all:
  nothing over 3.2 seconds reaches his usual exclamation. His anger is short
  ("Damn it Shiv. die!").

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"arrow"** (3), **"daughter"** (5), **"arrows"** (4). Revenge,
the hunt and his dead: "No one will stand between me and my revenge.", "You
stirred something in me that was best left sleeping.", "This hunt. is over!",
"Their spirits will guide my hand!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `orion_upgrade_power1_08`: "I will find their trail. and I will end them." | The hunter: grave, few words, a real pause in the middle. Third of twelve in the audition (0.50; the best scored 0.41). The first, "I've survived certain death before. I can do it again.", came out livelier than he is (-0.23 against his -0.35) and quicker; this one came out graver (-0.64) and at his pace. |
| `!` | `orion_enemy_shiv_unkillable_03` + `orion_angry_10`, joined: "Damn it Shiv. die! I'll fight 'till my dying breath!" | Cold fury, never excitement. Second of eighteen (0.69 against 0.49). The first paired his defiance with a call for help ("I need to find a place to rest!"); this pairs it with his angriest line and keeps pauses at commas better (0.25 s against 0.09 s). |
| `!!` / ALL CAPS | `orion_use_ability_refresher_03` + `orion_sad_03`, joined: "I can call on the spirits again! Victory is slipping through my fingers!" | The only pair that put "!!" clearly above "!" (+1.61; the next best gave +1.14). The audition's own choice. |
| Pause between sentences | 0.70 s inserted | Gives 0.92 s between sentences; his own full stop is 0.90 s. |
| Comma retries | 2 | A sentence with a comma is made 3 times over, all at once, and the take with the most pauses is kept. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero orion --name final`), against
the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 14.7 letters/s plain, 14.7 exclaimed | 16.5 letters/s |
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.16 s | 0.06 s |
| Silence at a full stop | 0.92 s | 0.90 s |
| Commas that came out under 0.1 s | 11 of 28 | |
| Arousal of "." lines | -0.59 | -0.35 |
| Arousal of "!" lines | +0.93 | +0.80 |
| Arousal of "!!" / CAPS lines | +1.66 | +2.90 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.726 | 0.814 (another hero scores 0.642) |
| Words a speech recogniser got wrong | 4% | 5% (of 306 words in 50 recordings) |

Graver than his recordings on plain lines (-0.59 against -0.35) and slower
than his median, by choice of the reference clip. The gap between sentences is
his own 0.9 s: the longest in the cast, so a three-sentence message takes a
while. Commas are his weak point (11 of 28 pass without a pause, with retries
on); he barely pauses at them himself.

## Not verified

Nobody has listened to this voice. Check whether 0.9 s between sentences is
too long for chat, even though it is his own; lowering `sentence_pause`
shortens it. He has no long angry recording, so "!" and "!!" are built from
pairs of two-second lines, and the shout uses a line that is urgent, not angry
("I can call on the spirits again!").

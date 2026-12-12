# Paradox (`chrono`)

Voice actor: Elle Newlands, per the wiki (also Horizon in Apex Legends).
Sources: deadlock.wiki pages *Paradox*, *Paradox/Lore* and *Paradox/Quotes*,
the game's subtitle file and hero biography, and measurement of her 1,743
subtitled recordings (56 minutes).

## Who she is

A member of Paradox, "a notorious thieves' guild... one that prides themselves
on constructing elaborate heists that target the most untouchable of
individuals and institutions" and shows what it steals in pop-up museums (the
game's biography). Each member wears a mask and takes the organisation's name.
The wiki describes this one as a bored rich woman turned master thief:
playful, jokey, clever, someone who likes to win with style and who turns
serious only when Paradox is disrespected ("Paradox, will remember this
insult.").

## How she talks

- **Tone**: playful and smug, in no hurry: "Sometimes you need time tricks.
  other times. you just need explosives.", "Yes Silver. you are a very scary
  bounty hunter."
- **Accent**: Scottish, per the wiki.
- **Pace**: 15.7 letters per second, with 0.06 s at a comma and 0.68 s at a
  full stop. Her long calm lines are much slower than that (9 to 13 letters a
  second): she takes her time over a taunt.
- **Range**: her usual exclamation is +1.00, the top tenth are at +1.83 and
  the most forceful line is +2.21. She has no long forceful line; her loud
  lines are calls of under two seconds.

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"museum"** (7), **"stealing"** (6), **"secrets"** (5),
**"interest"** (5), **"wall's"** (3), **"swapping"** (3), **"pulse"** (3),
**"blackmail"** (3), **"explosives"** (3), **"pace"** (3). Time, theft and
other people's failings: "Time's wasting. Heh. That was a little time joke.",
"I'm not gonna let you steal a whole island before I do.", "That gun has
history Holliday. I want it.", "High risk. high reward!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `chrono_kill_dynamo_01`: "For, such a brilliant mind, you made some stupid choices." | Smug and unhurried. Level first of nineteen in the audition (0.21) with the best voice match of the top five (0.80). The clip it tied with, and the audition's pick, was her time joke ("Time's wasting. Heh. That was a little time joke."): it has a two-second silence in it and sounded least like her (0.68). |
| `!` | `chrono_kill_lash_03` + `chrono_hunt_02`, joined: "Took out the egomaniac! You can't hide forever!" | A taunt. Third of the raised candidates (0.53). The two above it came out a third louder (+1.1 to +1.2) and one of them is used for the shout; with either as "!" the two levels would be the same. |
| `!!` / ALL CAPS | `chrono_desperation_power4_03` + `chrono_kill_haze_04` + `chrono_kill_ghost_01`, joined: "Surprise! Took out Haze! I took out Geist!" | Delight in the job, and the best score of any candidate at either level (0.07 as "!"). The audition's pick for both levels was an alarm call ("They took the Rejuvenator we need to be smart! They can't shoot through this!"): a little louder (+1.25 against +1.09 as a shout) but worried, and the same for "!" and "!!". |
| Pause between sentences | 0.40 s inserted | Gives 0.68 s between sentences; her own full stop is 0.68 s. |
| Speed | 1.14 | Her model talks slowly whatever clip it imitates: 12.3 letters a second on one-sentence lines, slower than three quarters of her own lines. Three other plain clips were measured in full and none was quicker. Sped up to the pace of her slower lines; pauses shrink with it. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero chrono --name final`), against
the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 14.0 letters/s plain, 15.9 exclaimed | 15.7 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.29 s | 0.06 s |
| Silence at a full stop | 0.68 s | 0.68 s |
| Commas that came out under 0.1 s | 7 of 28 | |
| Arousal of "." lines | -0.65 | -0.49 |
| Arousal of "!" lines | +0.74 | +1.00 |
| Arousal of "!!" / CAPS lines | +1.10 | +2.21 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.775 | 0.776 (another hero scores 0.569) |
| Words a speech recogniser got wrong | 7% | 8% (of 278 words in 50 recordings) |

The voice match is at its ceiling (0.775 against 0.776), and a recogniser gets
no more of her words wrong than it does on her real recordings. Plain chat is
at the pace of her slower lines and exclaimed chat at her median. Plain lines
come out flatter than her recordings (-0.65 against -0.49), and "!" a little
under her usual exclamation, so that "!!" has somewhere to go.

## Not verified

Nobody has listened to this voice. Two things to check. The speed-up: this is
the first voice here that is run faster than the model made it, and although
nothing measured went wrong (no glitched takes, commas kept), a stretch like
that can sound hurried. And whether flat plain lines still sound playful. The
Scottish accent is not measured by anything here.

# Sinclair (Savannah) (`magician_savannah`)

Voice actor: Andia Winslow, per the wiki. Sinclair is two people in one body;
this page is Savannah. Henry, the voice the hero starts every match with, has
his own page (`magician`). Sources: deadlock.wiki pages *Sinclair*,
*Sinclair/Lore* and *Sinclair/Quotes*, the game's subtitle file and hero
biography, and measurement of her 517 subtitled recordings (9 minutes).

## Who she is

"The Spectacular Savannah", a stage magician, married to Henry since just
after high school and bound to him by a blood mystic "for eternity" (the
game's biography). An accident on stage killed them both: "Henry claims
Savannah was out of position. Savannah says Henry didn't wait for his cue."
They share one body as "a bickering pair of ghosts", and in the game the voice
swaps between them each time the body dies. The wiki calls her the gentler and
more straightforward of the two.

## How she talks

- **Tone**: the same patter as Henry's, cooler and more level: "Can we please
  pretend to like each other for sixty minutes?", "You don't want Henry
  driving the body he makes, horrible decisions.", "The Spectacular Savannah,
  is here to make things right."
- **Accent**: none noted by the wiki.
- **Pace**: 17.8 letters per second, with 0.06 s at a comma and 0.60 s at a
  full stop. She never says two sentences in one recording, so no full stop of
  hers could be measured; the cast's typical 0.6 s stands in.
- **Range**: her usual exclamation is +0.85, the top tenth are at +1.77 and
  the most forceful line is +2.16. She has under ten minutes of recordings,
  nine tenths of them pings, and five lines outside the pings longer than
  three seconds.

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"henry"** (15), **"bolt"** (3). The act and the
marriage: "I am the spectacular savannah!", "Introducing the magnificent
Henry!", "I'll go fix Henry's mistakes!", "Yeah the feeling's mutual buddy.",
"Magic changes people!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `magician_savannah_select_07`: "You're about to watch something you've never seen in your life." | The same patter as Henry's, said more gently. Chosen from the wiki's description, and the audition's first choice of seven as well (0.49). Four of the other six produced glitched takes. |
| `!` | `magician_savannah_use_power2_02` + `magician_savannah_use_power2_03`, joined: "Meet my, lovely assistant! Introducing the magnificent Henry!" | The audition's first choice of twelve (0.42): the showman's introduction, as Henry's "!" is. It comes out close to her own level in the full check (+0.78 against +0.85). |
| `!!` / ALL CAPS | `magician_savannah_use_power2_02` + `magician_savannah_use_power1_08`, joined: "Meet my, lovely assistant! Time for some misdirection!" | The most forceful she produced of the twelve tried (+1.31). The audition used its "!" clips again, which left "!!" level with "!" in the full check (+0.86 and +0.80). A set of four of her loudest short lines, as Henry has, was louder (+1.61 against +1.23) but is map calls, not her act, and matched her voice a little less (0.64 against 0.65). |
| Pause between sentences | 0.40 s inserted | Gives 0.60 s between sentences; her own full stop is 0.60 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero magician_savannah --name
final`), against the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 18.0 letters/s plain, 18.4 exclaimed | 17.8 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.27 s | 0.06 s |
| Silence at a full stop | 0.60 s | 0.60 s |
| Commas that came out under 0.1 s | 7 of 28 | |
| Arousal of "." lines | -0.29 | -0.39 |
| Arousal of "!" lines | +0.78 | +0.85 |
| Arousal of "!!" / CAPS lines | +1.23 | +2.16 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.738 | 0.810 (another hero scores 0.553) |
| Words a speech recogniser got wrong | 5% | 2% (of 271 words in 47 recordings) |

With the 3% slow-down plain chat is at her pace (18.0 letters a second against
a median of 17.9) and close to her level (-0.29 against -0.39). "!" is near
her usual exclamation (+0.78 against +0.85) and "!!" is clearly above it
(+1.23). There are no glitched takes in 84. In a match, a chat message from
Sinclair is spoken whole by Henry or by her, picked at random for each
message; choosing "Sinclair (Savannah)" in the chat page always gives her.

## Not verified

Nobody has listened to this voice. It was trained on under ten minutes of
recordings, where most heroes have about fifty. A recogniser gets 5% of the
words wrong against 2% on her real recordings (one take of each of 21 lines,
so about three words more). Commas are held much longer than hers (0.27 s
against 0.06 s). Her full stop could not be measured, so the pause between
sentences is set to give the cast's typical one. Voice match is 0.74 against
0.81 overall and 0.65 on shouted lines; the real clips it is compared with
were also trained on, because none of her held-out clips is long enough.

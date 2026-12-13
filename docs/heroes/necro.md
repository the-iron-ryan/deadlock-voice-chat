# Graves (`necro`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages *Graves*,
*Graves/Lore* and *Graves/Quotes*, the game's subtitle file and hero
biography, and measurement of her 1,719 subtitled recordings (42 minutes).

## Who she is

Darcy Graves, a student at Blackmore Academy and a necromancer in training.
The game's biography: the daughter of "high-power defense attorneys", she
"grew up in a home where every conversation was a debate, argument, or
negotiation", and took her problems to the cemetery, where "the dead were
always there to listen". One day a voice answered, and led her to a lead-lined
box with a severed lich hand in it; the lich is now her mentor. The wiki
describes her as cynical and snarky, blunt, sensitive underneath; she skips
class and likes cats.

## How she talks

- **Tone**: deadpan teenage snark, fast and flat: "A condescending cop.
  Shocking.", "I might be able to help you Kelvin. not today obviously because
  I killed you but in the future." Raised, she is annoyed or cheerfully
  morbid, never heroic.
- **Accent**: none noted by the wiki.
- **Pace**: 18.3 letters per second, with 0.06 s at a comma and 0.54 s at a
  full stop. One of the fastest talkers in the cast.
- **Range**: her usual exclamation is +1.00, the top tenth are at +1.61 and
  the most forceful line is +1.93. She almost never raises her voice: outside
  the pings only a couple of lines reach her usual exclamation.

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"mentor"** (15), **"grave"** (8), **"warlord"** (3),
**"animating"** (3), **"skulls"** (5), **"necromancy"** (3), **"cross"** (3).
The dead and her mentor: "My mentor thanks you for throwing away your lives.",
"The dead can be so pushy sometimes.", "I am the Reaper's handmaiden!", "This
is gonna make class awkward next week."

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `necro_kill_inferno_04`: "The people who worked at Pier thirty-one don't have kind things to say about you Infernus." | Deadpan, speaking for the dead. The audition's first choice of twelve (0.52). The blunter lines picked from the wiki's description ("Look, I think she's great but, objectively she's ugly as sin.") scored nearly as well (0.66) but ran quicker (20.3 letters a second in the audition against 19.1), and slowing the whole voice to match would have dragged her exclaimed lines below her own pace. |
| `!` | `necro_desperation_power4_03` + `necro_kill_inferno_02`, joined: "You can't run from me! For God's sake Infernus stop trying to light me on fire!" | Annoyed, not heroic. Third of eighteen in the audition (0.65). |
| `!!` / ALL CAPS | `necro_desperation_power4_03` + `necro_ally_shiv_unkillable_01` + `necro_desperation_power4_05`, joined: "You can't run from me! Shiv is still in this! I am the Reaper's handmaiden!" | Her proclamation, the most forceful she produced of the eighteen tried (+1.09). The audition used these three for "!" as well, which left "!!" no louder than "!" (+1.04 against +0.99). |
| Pause between sentences | 0.36 s inserted | Gives 0.55 s between sentences; her own full stop is 0.54 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero necro --name final`), against
the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 18.1 letters/s plain, 18.3 exclaimed | 18.3 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.17 s | 0.06 s |
| Silence at a full stop | 0.55 s | 0.54 s |
| Commas that came out under 0.1 s | 10 of 28 | |
| Arousal of "." lines | -0.79 | -0.52 |
| Arousal of "!" lines | +0.78 | +1.00 |
| Arousal of "!!" / CAPS lines | +1.04 | +1.93 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.724 | 0.779 (another hero scores 0.498) |
| Words a speech recogniser got wrong | 4% | 5% (of 317 words in 50 recordings) |

Plain and exclaimed chat are both at her pace (18.1 and 18.3 letters a second
against a median of 18.3), sentences are spaced as hers are (0.55 s against
0.54 s), there are no glitched takes in 84, and a recogniser gets 4% of the
words wrong against 5% on her real recordings. "!!" is now above "!" (+1.04
against +0.78); with the audition's picks they were level.

## Not verified

Nobody has listened to this voice. Both raised levels are modest: "!" is below
her usual exclamation (+0.78 against +1.00) and "!!" is well short of her most
forceful line (+1.93); no clip tried produced more than +1.09. Plain chat is
flatter than her usual line (-0.79 against -0.52), which suits deadpan but may
read as bored. Voice match is 0.72 against a ceiling of 0.78.

# Solomon (`chessmaster`)

Voice actor: Carl Lumbly, per the wiki. Sources: deadlock.wiki pages
*Solomon*, *Solomon/Lore* and *Solomon/Quotes*, the game's subtitle file and
hero biography, and measurement of his 1,738 subtitled recordings (57
minutes).

## Who he is

A Central Park chess hustler. The game's biography: "In a world that moves too
fast, Solomon is content to stop and listen. Offering a friendly ear and good
counsel, Solomon has found himself sitting across the chess table from
tourists, criminals, and titans of industry." Chess, to him, is "an equalizer.
A way for him to connect to people from all walks of life on an even playing
field." The wiki describes him as patient, thoughtful, calm and collected,
honest without being cruel: a man who has lived a long, good life.

## How he talks

- **Tone**: slow, warm and unhurried; advice, not orders: "I believe it. But
  it's important to slow down sometimes.", "Who knows what will happen. That's
  what makes life exciting." Raised, he is firm, never frantic.
- **Accent**: the wiki: his accent "seems to be Jamaican".
- **Pace**: 12.5 letters per second, with 0.14 s at a comma and 0.72 s at a
  full stop. Among the slowest talkers in the cast and, with The Doorman, the
  one who pauses longest at a comma.
- **Range**: his usual exclamation is +0.77, the top tenth are at +1.82 and
  the most forceful line is +2.53.

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"bishop"** (11), **"rook"** (10), **"queen"** (11),
**"gambit"** (4), **"knight"** (3). Chess and the park: "First rule of the
hustle. let them think they're winning!", "If you control the pace of battle.
you control the outcome!", "No. one better disrespect, the queen.", "God I
love this city!", "A shame. I liked playing chess with him."

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `chessmaster_kill_lash_05`: "The myth you sell to people is so, much less interesting than the man you truly are." | Honest without cruelty, and unhurried. Chosen from the wiki's description. Second of eighteen in the audition (0.39) and one of the two closest to his own plain level (-0.24 against -0.27). The audition's first choice (0.23; "Who knows what will happen. That's what makes life exciting.") crammed short words together in 3 takes of 84 in the full check; this clip did so in none. |
| `!` | `chessmaster_desperation_power4_03`: "First rule of the hustle. let them think they're winning!" | The hustler: firm, never frantic. Third of fourteen in the audition (1.05), and at his own level in the full check (+0.86 against +0.77); the audition's first choice came out lower (+0.47). |
| `!!` / ALL CAPS | `chessmaster_desperation_power1_04` + `chessmaster_killstreak_start_05` + `chessmaster_kill_shiv_04`, joined: "I'm still in this! God I love this city! I've stopped the slasher!" | Defiance and joy, not panic. The audition used its "!" clip again, which left "!!" no louder than "!" (+0.46 against +0.47). Only one other set shouted as loud, and it is a cry for help ("I need some protection! They took out Viscous!"). |
| Pause between sentences | 0.41 s inserted | Gives 0.73 s between sentences; his own full stop is 0.72 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero chessmaster --name final`),
against the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 12.4 letters/s plain, 13.5 exclaimed | 12.5 letters/s |
| Silence where nothing is written | 0.06 s | 0.08 s |
| Silence at a comma | 0.14 s | 0.14 s |
| Silence at a full stop | 0.73 s | 0.72 s |
| Commas that came out under 0.1 s | 9 of 28 | |
| Arousal of "." lines | -0.34 | -0.27 |
| Arousal of "!" lines | +0.86 | +0.77 |
| Arousal of "!!" / CAPS lines | +1.50 | +2.53 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.754 | 0.836 (another hero scores 0.527) |
| Words a speech recogniser got wrong | 9% | 10% (of 312 words in 50 recordings) |

Plain chat is at his pace (12.4 letters a second against a median of 12.5) and
near his own level (-0.34 against -0.27). Commas and full stops are spaced as
his are (0.14 s against 0.14 s, and 0.73 s against 0.72 s). There are no
glitched takes in 84, and a recogniser gets 9% of the words wrong against 10%
on his real recordings. "!" is at his usual exclamation (+0.86 against +0.77)
and "!!" is clearly above it (+1.50); with the audition's picks the two were
level.

## Not verified

Nobody has listened to this voice. The wiki says his accent seems to be
Jamaican, and nothing here measures whether it came through. In one test line
the recogniser misheard all three names ("Billy, Haze, Abrams, get over
here."). Voice match is 0.75 against a ceiling of 0.84.

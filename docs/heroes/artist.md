# Violet (`artist`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages *Violet*,
*Violet/Lore* and *Violet/Quotes*, the game's subtitle file and hero
biography, and measurement of her 2,032 subtitled recordings (49 minutes).

## Who she is

An art student on a full ride, doing well for her age and afraid of "dying a
failure". The wiki describes her as hardworking and ambitious, insecure
underneath, nervous about the ritual, with a problem with authority. The
game's files mark her as still in development; she is included because she has
a full set of voice lines and a wiki page.

## How she talks

- **Tone**: young and casual, quick, a little nervous, funniest when deflating
  someone ("Wow Graves. You're, so. edgy."); excited when it is about the work.
- **Accent**: none noted by the wiki.
- **Pace**: 18.0 letters per second, with 0.08 s at a comma and 0.68 s at a
  full stop. A fast talker with a long full stop.
- **Range**: her usual exclamation is +0.89, the top tenth are at +1.80 and
  the most forceful line is +2.48.

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"paint"** (22), **"art"** (19), **"painting"** (13),
**"painted"** (5), **"canvas"** (5), **"west"** (4), **"jamie"** (4),
**"ink"** (5), **"drawing"** (5), **"poster"** (3), **"student"** (5),
**"page"** (3). Her subjects are painting and being a student: "Paint fast
paint fast!", "I'm just a student!"

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `artist_kill_fencer_04`: "I'm an art major. I know how to deal with pretentious assholes." | Young, casual and dry; chosen from the wiki's description. Sixth of fourteen in the audition (0.65). The audition's first choice (0.44; "I can't be too mad at her, I'd hate the Hathorne's too if I were her.") came out flatter than she is in the full check (-0.70 against -0.38) and held commas for 0.21 s against her 0.08 s; this clip is at her own level (-0.37) and keeps her commas (0.08 s). |
| `!` | `artist_desperation_power3_05` + `artist_enemy_haze_kill_when_invisible_03`, joined: "Gotta finish this piece before I'm dead! She thought she was being sneaky!" | Worked up about the art. Fifth of eighteen in the audition (1.38). Chosen over the first (0.79; "You won't get in the way of my dreams! Stop bickering and get out of my way!"), which held commas for 0.50 s against her 0.08 s and was no more forceful (+0.53 against +0.67). |
| `!!` / ALL CAPS | `artist_desperation_power3_03` + `artist_kill_ghost_04`, joined: "Paint fast paint fast! I took out Lady Geist! Oh god I took out Lady Geist!" | The most forceful she produced of the eighteen tried (+1.44). The audition used its "!" clips again, which left "!!" level with "!" in the full check (+0.60 and +0.58). |
| Pause between sentences | 0.50 s inserted | Gives 0.68 s between sentences; her own full stop is 0.68 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero artist --name final`), against
the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 18.2 letters/s plain, 17.5 exclaimed | 18.0 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.08 s | 0.08 s |
| Silence at a full stop | 0.68 s | 0.68 s |
| Commas that came out under 0.1 s | 15 of 28 | |
| Arousal of "." lines | -0.37 | -0.38 |
| Arousal of "!" lines | +0.66 | +0.89 |
| Arousal of "!!" / CAPS lines | +1.31 | +2.48 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.716 | 0.823 (another hero scores 0.506) |
| Words a speech recogniser got wrong | 10% | 6% (of 374 words in 50 recordings) |

These figures are with her 7% slow-down; at full speed plain chat was 20.2
letters a second.

## Not verified

Nobody has listened to this voice. The recogniser's 10% is one take of each of
21 lines, about four words more than her own rate would give, and the misheard
words are short ones ("mid", "lane", "rats"). "!" comes out below her usual
exclamation. Because the game's files mark her as still in development, her
lines may change.

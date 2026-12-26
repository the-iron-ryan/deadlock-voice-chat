# Calico (`nano`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages *Calico*,
*Calico/Lore* and *Calico/Quotes*, the game's subtitle file and hero
biography, and measurement of her 1,839 subtitled recordings (51 minutes).

## Who she is

A contract killer who left The Baxter Society "once she realized that killing
monsters for free was less profitable than killing people for money" (the
game's biography). The wiki describes a snob: superior, classy and cutting,
and soft only with her cat, Ava.

## How she talks

- **Tone**: cool, clipped and condescending: "Darling, if you thought you
  could collect the bounty on me, you are sorely mistaken." Her loudest lines
  are contempt, not anger.
- **Accent**: Received Pronunciation British, per the wiki.
- **Pace**: 17.1 letters per second, with 0.06 s at a comma and 0.48 s at a
  full stop.
- **Range**: her usual exclamation is +0.82, the top tenth are at +1.76 and
  the most forceful line is +2.78.

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"ava"** (32), **"darling"** (3). Her subjects are Ava
and her own excellence: "She had talent, she's just not me!", "Don't swallow
the goo Ava!"

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `nano_kill_doorman_02`: "I don't care if he tried to kill me, The Baroness is still the best hotel in Manhattan." | The snob: cool, brisk and unbothered. Chosen from the wiki's description; first of fourteen in the audition (0.31), level with two others. |
| `!` | `nano_ally_forge_killed_in_lane_01` + `nano_match_start_werewolf_nano_convo02_07`, joined: "Damn it Mc Ginnis stop dying! Ignore her Ava. she's an idiot!" | Sharp contempt with her composure kept. Chosen for the character; first of seventeen in the audition (0.41). |
| `!!` / ALL CAPS | `nano_kill_chrono_04` + `nano_ally_forge_killed_in_lane_01`, joined: "Next time, just stay out of my way! Damn it Mc Ginnis stop dying!" | Her most forceful lines are contempt too, and short. Chosen for the character; first of eighteen in the audition (+1.42). |
| Pause between sentences | 0.23 s inserted | Gives 0.47 s between sentences; her own full stop is 0.48 s. |
| Comma retries | 2 | A sentence with a comma is made 3 times at once and the take with the most pauses is kept. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero nano --name final`), against
the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 17.6 letters/s plain, 16.4 exclaimed | 17.1 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.32 s | 0.06 s |
| Silence at a full stop | 0.47 s | 0.48 s |
| Commas that came out under 0.1 s | 2 of 28 | |
| Arousal of "." lines | -0.26 | -0.35 |
| Arousal of "!" lines | +0.99 | +0.82 |
| Arousal of "!!" / CAPS lines | +1.46 | +2.78 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.743 | 0.766 (another hero scores 0.555) |
| Words a speech recogniser got wrong | 7% | 8% (of 314 words in 50 recordings) |

Without comma retries, 8 of 28 commas missed their pause. Plain chat is
quicker than her median by no more than two runs of the same test differ by.

## Not verified

Nobody has listened to this voice. The accent is the thing to check: nothing
here measures it. Her shout is modest (+1.46 against a top of +2.78) because
her loudest recordings are two-second lines, and the loudest pair of them came
out quieter than this one.

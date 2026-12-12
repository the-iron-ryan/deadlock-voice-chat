# Calico (`nano`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages *Calico*,
*Calico/Lore* and *Calico/Quotes*, the game's subtitle file and hero
biography, and measurement of her 1,839 subtitled recordings (51 minutes).

## Who she is

A contract killer. The game's biography: "Once a decorated member of The
Baxter Society, Calico left the august order once she realized that killing
monsters for free was less profitable than killing people for money", and is
now "living her best life ending someone else's". The wiki calls her the most
dangerous woman on the planet and a snob: superior, classy and cutting, with
opinions on wine, art and fashion, and a cat, Ava, the one creature she is
soft with.

## How she talks

- **Tone**: cool, clipped and condescending: "Darling, if you thought you
  could collect the bounty on me, you are sorely mistaken.", "It's important
  to surround yourself with disposable I mean. good, people." She does not
  lose her composure; her loudest lines are contempt, not anger.
- **Accent**: Received Pronunciation British, per the wiki.
- **Pace**: 17.1 letters per second, with 0.06 s at a comma and 0.48 s at a
  full stop. Brisk, with a short full stop.
- **Range**: her usual exclamation is +0.82, the top tenth are at +1.76 and
  the most forceful line is +2.78.

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"ava"** (32), **"darling"** (3). Ava, and her own
excellence: "I don't have an ego, I'm just honest It's not my fault I'm
amazing.", "She had talent, she's just not me!", "Cover your ears Ava, the bad
man has no idea what he's talking about.", "Don't swallow the goo Ava!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `nano_kill_doorman_02`: "I don't care if he tried to kill me, The Baroness is still the best hotel in Manhattan." | The snob: cool, brisk and unbothered by an attempt on her life. Chosen from the wiki's description and then first of fourteen in the audition (0.31), level with two others. |
| `!` | `nano_ally_forge_killed_in_lane_01` + `nano_match_start_werewolf_nano_convo02_07`, joined: "Damn it Mc Ginnis stop dying! Ignore her Ava. she's an idiot!" | Sharp contempt with her composure kept. Chosen for the character and first of seventeen in the audition (0.41). |
| `!!` / ALL CAPS | `nano_kill_chrono_04` + `nano_ally_forge_killed_in_lane_01`, joined: "Next time, just stay out of my way! Damn it Mc Ginnis stop dying!" | Her most forceful lines are contempt too, and short. Chosen for the character and first of eighteen in the audition (+1.42). |
| Pause between sentences | 0.23 s inserted | Gives 0.47 s between sentences; her own full stop is 0.48 s. |
| Comma retries | 2 | A sentence with a comma is made 3 times over, all at once, and the take with the most pauses is kept. |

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

Close to her throughout. With comma retries on, all but two commas get their
pause (2 of 28 missed; 8 without). Plain chat is a shade quicker than her
median (17.6 against 17.1 letters a second), within what two runs of the same
test differ by, and a recogniser does as well on the synthesised voice as on
her real one.

## Not verified

Nobody has listened to this voice. The accent is the thing to check: the wiki
says Received Pronunciation, and nothing here measures an accent. Her shout is
modest (+1.46 against a top of +2.78): her loudest recordings are two-second
lines, and the loudest pair of them came out quieter than this one.

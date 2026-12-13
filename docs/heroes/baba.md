# Baba (`baba`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages *Baba*,
*Baba/Lore* and *Baba/Quotes*, the game's subtitle file and hero biography,
and measurement of her 1,755 subtitled recordings (46 minutes).

## Who she is

The Central Park Pigeon Lady. The game's biography lists what every New Yorker
hopes to do once: "See a Broadway show. Ice Skate at Rockefeller Center during
Christmas season. Get yelled at by the Central Park Pigeon Lady. Because Baba
is more than just an old woman that feeds spirit pigeons in the park... she's
an institution." She may have sat on the same bench for fifty years and may
lead the Soho Coven; "One thing's for sure though... she's a New Yorker", and
she will not watch "a bunch of tourists tear apart Manhattan". The wiki
describes her as cranky, rude and ill-tempered, tender now and then. The
game's files mark her as still in development; she has a full set of voice
lines and a wiki page, so she is included.

## How she talks

- **Tone**: a crotchety old New Yorker who has seen it all: "End of the world.
  people are so damn dramatic these days.", "Every werewolf I've ever met has
  been a pain in my ass.", "Sorry dearie, I have obligations to the Soho
  Coven." Raised, she is scolding.
- **Accent**: none noted by the wiki; New York in every line ("dearie",
  "Bubbe", "I'm tellin' ya").
- **Pace**: 15.8 letters per second, with 0.08 s at a comma and 0.43 s at a
  full stop. A short full stop: she does not wait for you to answer.
- **Range**: her usual exclamation is +0.89, the top tenth are at +1.68 and
  the most forceful line is +2.29.

## Catch phrases and signature words

Words that are mostly hers, counted against the whole cast (number of her
lines in brackets): **"bench"** (16), **"mildred"** (10), **"dearie"** (6),
**"soho"** (8), **"coven"** (9), **"tea"** (7), **"birds"** (8), **"brewing"**
(4), **"yahoos"** (3), **"bunko"** (3), **"kiss"** (4), **"cup"** (3).
Tourists, the city and her age: "Psh. Tourists!", "Long Island isn't yours and
it's, never gonna be yours.", "Arthritis is a bitch, sorry!", "Kiss my ass
mildred!", "Viscous. you are coming to Bunko night and I'm not taking no for
an answer."

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `baba_ally_haze_interrupt_with_finesse_01`: "O K, so the government isn't completely useless after all." | A cranky New Yorker's grudging praise. Chosen from the wiki's description, and the audition's first choice of fifteen as well (0.08), by a clear margin: the next scored 0.47. |
| `!` | `baba_enemy_tengu_flies_away_02`: "I didn't think the Savior of Spanish Harlem would be such a coward!" | Scolding. Chosen from the wiki's description, and the audition's first choice of fifteen as well (0.41). |
| `!!` / ALL CAPS | `baba_enemy_astro_lassoed_02` + `baba_enemy_shiv_unkillable_01`, joined: "This, isn't your jurisdiction Holliday! Help me kill this crazy sonofabitch!" | The most forceful she produced of the fifteen tried (+2.02). Chosen from the wiki's description, and the audition's first choice as well (0.58). |
| Pause between sentences | 0.20 s inserted | Gives 0.42 s between sentences; her own full stop is 0.43 s. |
| Laugh | `baba_use_power2_10`: `<fun loving cackle>`, 1.9 s | The wiki calls her "a cackling force". Her recorded cackle is played when a message laughs (`lol`, `haha`, `lmao`), once per message; the words around it are spoken as usual. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero baba --name final`), against
the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 16.0 letters/s plain, 16.5 exclaimed | 15.8 letters/s |
| Silence where nothing is written | 0.04 s | 0.06 s |
| Silence at a comma | 0.16 s | 0.08 s |
| Silence at a full stop | 0.42 s | 0.43 s |
| Commas that came out under 0.1 s | 6 of 28 | |
| Arousal of "." lines | -0.33 | -0.42 |
| Arousal of "!" lines | +0.85 | +0.89 |
| Arousal of "!!" / CAPS lines | +1.80 | +2.29 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.724 | 0.775 (another hero scores 0.546) |
| Words a speech recogniser got wrong | 9% | 10% (of 342 words in 50 recordings) |

Every level is close to her own: plain chat is at -0.33 against -0.42, "!" is
at her usual exclamation (+0.85 against +0.89), and "!!" is well above it
(+1.80; her most forceful line is +2.29). Plain chat is at her pace (16.0
letters a second against a median of 15.8), sentences are spaced as hers are
(0.42 s against 0.43 s), there are no glitched takes in 84, and a recogniser
gets 9% of the words wrong against 10% on her real recordings. A message that
is only a laugh (`lol`, `LMAO`, `hahaha`) returns the recorded cackle without
any synthesis.

## Not verified

Nobody has listened to this voice, nor to how the recorded cackle sits beside
synthesised speech. Commas are held longer than hers (0.16 s against 0.08 s).
Voice match is 0.72 against a ceiling of 0.78. The game's files mark her as
still in development, so her lines may change.

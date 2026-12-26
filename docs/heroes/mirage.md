# Mirage (`mirage`)

Voice actor: Fareed Ward, per the wiki. Sources: deadlock.wiki pages *Mirage*,
*Mirage/Lore* and *Mirage/Quotes*, the game's subtitle file and hero
biography, and measurement of his 1,631 subtitled recordings (48 minutes).

## Who he is

The human bodyguard of the Djinn ambassador Nashala Dion. The wiki describes
him as "normally calm and well-spoken, but also has a tendency to shout
during combat": the screaming is a joke other heroes make at his expense.

## How he talks

- **Tone**: calm, formal and courteous, with a diplomat's phrasing ("A courageous, albeit. futile attempt."); then, in a fight, at the top of his voice.
- **Accent**: none noted by the wiki.
- **Pace**: 15.4 letters per second, with 0.08 s at a comma and a long 0.84 s at a full stop, one of the longest in the cast.
- **Range**: his usual exclamation is +1.02, the top tenth are at +1.58 and the most forceful line is +2.16. The loud lines are all short: battle cries of a second and a half ("For the djinn!").

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"nashala"** (29), **"djinn"** (33), **"nashala's"** (8),
**"vessel"** (3), **"tornado"** (3), **"wind"** (6). Nashala and the Djinn:
"The Djinn's enemies. are my enemies." and "I'm willing to die for Nashala.
and I'm certainly willing to kill for her."

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `mirage_kill_chrono_03`: "The Djinn won't rest until Paradox, is dismantled." | Calm and formal. Chosen from the wiki's description and then first of fourteen in the audition (0.35). With it plain chat measures exactly at his own level (-0.55 against -0.56). |
| `!` | `mirage_leave_base_05` + `mirage_use_unstoppable_03`, joined: "This. is our moment of triumph! Your abilities, are useless!" | A proclamation, not a scream. Chosen for the character and first of eighteen in the audition (0.19). |
| `!!` / ALL CAPS | `mirage_use_power1_10` + `mirage_desperation_power3_04` + `mirage_use_power2_07`, joined: "Don't let them escape! For the djinn! I will not, fail Nashala!" | The scream the cast teases him about: his three loudest lines joined, the loudest of the eighteen candidates (+1.82). The audition preferred a quieter triple ("Release the ambassador! Damn you Bebop! Don't let them escape!", +1.55) that sounded a little more like him (0.64 against 0.58). |
| Pause between sentences | 0.61 s inserted | Gives 0.84 s between sentences; his own full stop is 0.84 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero mirage --name final`), against
the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 14.3 letters/s plain, 13.6 exclaimed | 15.4 letters/s |
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.26 s | 0.08 s |
| Silence at a full stop | 0.84 s | 0.84 s |
| Commas that came out under 0.1 s | 3 of 28 | |
| Arousal of "." lines | -0.55 | -0.56 |
| Arousal of "!" lines | +1.23 | +1.02 |
| Arousal of "!!" / CAPS lines | +1.73 | +2.16 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.687 | 0.748 (another hero scores 0.680) |
| Words a speech recogniser got wrong | 4% | 4% (of 302 words in 50 recordings) |

Exclaimed lines being slower than plain ones matches his proclamations.

## Not verified

Nobody has listened to this voice. The scream is the part to check: the
audition scored it the least like him of the loud candidates (0.58, where
another hero scores about 0.6). The audition's own choice is quieter and closer to his voice. Speaker similarity overall was the lowest of the new heroes
against its ceiling when he was measured (0.69 against 0.75).

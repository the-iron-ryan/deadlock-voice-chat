# Lash (`lash`)

Voice actor: Andrew Bowen (Johnny Cage in Mortal Kombat, another vain
fighter, as the wiki points out). Sources: deadlock.wiki pages *Lash*,
*Lash/Lore* and *Lash/Quotes*, the game's subtitle file, and measurement of
his 1,577 subtitled recordings (57 minutes).

## Who he is

Jacob Lash, champion of the Bear Pit, the underground fight club. A
stevedore with anchor tattoos who wants the Patrons to prove his greatness
(his wish is a world without Bebop, the one fighter who has beaten him).
The wiki: "extremely arrogant and vain". He speaks of himself in the third
person as "The Lash", calls himself "the god of combat", gives everyone a
nickname instead of their name (Glowstick, Matchstick, Four-Arms, Grandpa,
Murder Hobo), and flirts with every woman on his team except Vindicta, who
frightens him. He knows people hate him and reads it as envy. Underneath,
he does not like hurting people, only winning, and when he is losing he
wonders if he is "all talk".

## How he talks

- **Tone**: swagger. Loud, pleased with himself, trash talk delivered as
  fact; a wrestling promo. The doubt shows only in his losing lines.
- **Accent**: none noted by the wiki. One hero calls him "a Celtics fan",
  a Boston jibe.
- **Pace**: unhurried for a loudmouth, 13.7 letters per second. He lets a
  line land: his commas are real pauses (0.12 s) and a full stop is 0.66 s.
- **Range**: wide at the top (his loudest line is at +2.61), but his usual
  exclamation is only +0.74: most of the swagger is said, not shouted.

## Catch phrases and signature words

Counted against the rest of the cast: **"The Lash"** (61 lines; "The Lash
is...", "The Lash doesn't..."), **"I'm better than you"**, **"You're
welcome."** (9 lines), **"greatness"**, **"a god"** / **"the god of
combat"**, **"what it takes"**, **"the Bear Pit"**, **"a fight"**, **"you
wanna..."**, **"boy"**. The wiki's picks: "You see not everyone can handle
the weight of being the best fighter on god's green earth." and "Winning's
my business, and business is good."

Typing one of his recorded lines plays the recording.

Pronunciations fixed for his lines: `boush` (his punch noise, "bohsh"),
`konichiwa`, `rejuve`, `succubus`, `fashionista`, `provocateurs`,
`pushovers`, `unintelligent`, `pff`, and a subtitle typo, `godforskaken`.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `lash_kill_orion_02`: "The Lash had to make an exception to his \"don't punch old people\" rule." | Third person, pleased with himself, at speaking level. Best of the calm clips auditioned: his level exactly, a comma pause, no glitches. |
| `!` | `lash_leave_base_03`: "Time to make a grand entrance." | The showman. Best of twelve tried. |
| `!!` / ALL CAPS | `lash_use_curse_03` + `lash_use_vampiric_burst_02`, joined: "They're really about to hate me. I'll drain their life..." | The loudest result of thirteen. |
| Pause between sentences | 0.36 s inserted | Gives 0.66 s between sentences, his own full stop. |
| Comma retries | 2 | A sentence with a comma is made three times over, all at once, and the first take with the most pauses is kept. Missed commas went from 3 to 1 of 28. Three takes made together take about 40% longer than one. |

The audition's picks stood for all three levels.

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero lash`), against the same
measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.36 s | 0.12 s |
| Silence at a full stop | 0.66 s | 0.66 s |
| Commas that came out under 0.1 s | 1 of 28 | |
| Arousal of "." lines | -0.10 | -0.25 |
| Arousal of "!" lines | +0.98 | +0.74 |
| Arousal of "!!" / CAPS lines | +1.30 | +2.61 (his most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.767 | 0.812 (Rat King scores 0.665 against him) |
| Words a speech recogniser got wrong | 4% | |

By level, similarity is 0.79 on plain lines, 0.73 on "!" and 0.71 on "!!";
his real recordings score 0.82, 0.80 and 0.74.

## Not verified

Nobody has listened to this voice yet. Everything comes out a notch louder
than he is: plain lines at -0.10 against -0.25, "!" at +0.98 against +0.74.
For Lash that may be no bad thing, but it was not aimed for. The
similarity model finds Rat King unusually close to him (0.665, the highest
"other hero" score of the cast), so that score separates him less well than
it does the others. Two of his training lines had a stressed word ("NO!",
"NOT") labelled as spelled-out letters; fixed for any retrain, not
retrained for.

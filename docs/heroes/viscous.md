# Viscous (`viscous`)

Voice actor: Yuri Lowenthal. Sources: deadlock.wiki pages *Viscous*,
*Viscous/Lore* and *Viscous/Quotes*, the game's subtitle file, and
measurement of his 1,895 subtitled recordings (73 minutes).

## Who he is

A psychic sea anemone from the Deep, under the Bermuda Triangle, walking
around New York in a body made of goo. Something called the Adversary is
killing everyone at home, and he wants the Patrons to stop it. Meanwhile he
is, in everyone's words, a tourist: he wants to see *South Pacific*, free his
"brothers" from the aquarium and try climbing stairs. The wiki: "innocent and
optimistic, eager to learn about the surface world and make new friends",
"socially awkward", very literal, new to sarcasm, and surprised to find that
he enjoys violence.

## How he talks

- **Tone**: bright, guileless, eager. He compliments people he is about to
  fight and says exactly what he means. Serious only about the Adversary.
- **Voice**: processed to sound wet and rubbery, which the model has to
  reproduce along with the words.
- **Pace**: the slowest talker so far, 10.7 letters per second (Deadman
  Danny 16.9). He stops for 0.70 s at a full stop, and his commas are small
  pauses (0.12 s).

## Catch phrases and signature words

Counted against the rest of the cast: **"the Cube"**, **"goo"** / **"I'm
goo"**, **"the Deep"**, **"the Adversary"**, **"roll"** ("I'm going to
roll"), **"the surface"**, **"be friends"**, **"I like your..."**, **"seemed
nice"**, **"Hi!"**, **"Bye!"**, **"wow"**, **"silly"**, **"scary"**,
**"sad"**. The wiki's pick: "Cubes are for healing. Balls are for murder!"

Typing one of his recorded lines plays the recording.

Pronunciations fixed for his lines: `protoplasmic`, `oubliette`, `tricksy`,
`Ratannia`, `aww`. His stretched words ("Cuuube", "Goooooooooo",
"maaaaagic") are cut back to the plain word before the model sees them.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `viscous_kill_bookworm_04`: "Maybe later we could be friends, Paige." | His usual self: friendly to someone he has just killed. The audition's own pick, "If you don't die today I'll tell you everything.", measured slightly better on commas (4 missed of 28 against 6, before retries) but is from the one conversation where he is grave, about the Adversary. This clip matches his voice as well (0.80 against 0.80) and gives a comma nearer his own length. A third candidate, "He loves Fairfax Industries as much as I love the cube.", missed 8. |
| `!` | `viscous_ally_krill_killed_in_lane_01` + `viscous_enemy_krill_grabbed_02`, joined: "They took out Krill! Someone help me!" | Two short alarms joined. Best of twelve tried: pauses kept, no glitches. |
| `!!` / ALL CAPS | `viscous_kill_ghost_03` + `viscous_ally_shiv_killed_in_lane_01`, joined: "I stopped Geist! They stopped Shiv!" | The loudest result of thirteen. |
| Pause between sentences | 0.31 s inserted | Gives 0.70 s between sentences, his own full stop. |
| Comma retries | 2 | A sentence with a comma is made three times over, all at once, and the first take with the most pauses is kept. Missed commas went from 6 to 3 of 28. Three takes made together take about 40% longer than one. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero viscous`), against the same
measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.10 s | 0.08 s |
| Silence at a comma | 0.17 s | 0.12 s |
| Silence at a full stop | 0.70 s | 0.70 s |
| Commas that came out under 0.1 s | 3 of 28 | |
| Arousal of "." lines | -0.29 | -0.31 |
| Arousal of "!" lines | +0.98 | +0.75 |
| Arousal of "!!" / CAPS lines | +1.39 | +2.08 (his most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.758 | 0.816 (Rat King scores 0.480 against him) |
| Words a speech recogniser got wrong | 4% | |

Without retries six commas were swallowed, five of them in the list
"Billy, Haze, Abrams,"; with them the list comes out whole and three are
missed elsewhere.

His raised voice drifts from him more than it should. By level, similarity
is 0.80 on plain lines, 0.71 on "!" and 0.67 on "!!", while his real
recordings hold steady (0.81 calm, 0.79 forceful, 0.79 shouted): when the
real Viscous shouts he still sounds like goo, and the model loses some of
that. No louder reference kept more of it.

## Not verified

Nobody has listened to this voice yet. The wet, rubbery processing is the
thing most worth checking by ear; the similarity score suggests it is there
on plain lines and thinner on loud ones. "!" comes out a little hotter than
his usual exclamation (+0.98 against +0.75).

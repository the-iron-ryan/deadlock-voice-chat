# Venator (`priest`)

Voice actor: not credited on the wiki. Sources: deadlock.wiki pages
*Venator*, *Venator/Lore* and *Venator/Quotes*, the game's subtitle file, and
measurement of his 1,682 subtitled recordings (51 minutes).

## Who he is

Father Quinn Rourke, a Venator of Saint Benedict: "the Vatican's Assassin",
"the Vampire Hunter". "Venator" is Latin for hunter. He has been sent to New
York because an ancient evil is stirring there, means to kill the Patrons,
and expects to die doing it. He is "relentless, righteous", and often called
angry and unhinged; he judges people by what they do, not what they are, and
calls himself "a flawed man who judges others". He accepts collateral damage,
carries the guilt, and likes whiskey.

## How he talks

- **Accent**: Irish (the wiki: he "seems to have originated from Ireland,
  based on his accent").
- **Tone**: grave and stern; a sermon delivered with a gun. Weary conviction
  when calm, righteous wrath when not.
- **Pace**: quick inside a sentence (16.1 letters per second, nearly
  Deadman Danny's patter, and commas are not pauses: 0.06 s), then a long
  stop: 0.69 s at a full stop. He delivers a verdict and lets it land.
- **Range**: wide. His top tenth of exclamations is at +1.76, the highest
  so far, and he sustains it: 33 of his lines over a second and a half are
  true shouts (The Doorman has 23, Vyper 20).

## Catch phrases and signature words

Counted against the rest of the cast: **"the Lord"**, **"the wicked"**,
**"evil"**, **"burn"**, **"fire"**, **"the hunt"**, **"mercy"**,
**"resolve"**, **"child"** (how he addresses people), **"needs to be
done"**, **"a Venator"**. He prays in Latin: "In nomine Patris, et Filii, et
Spiritus Sancti." The wiki's picks: "I'll wear them down!" and "Die,
monster!"

Typing one of his recorded lines plays the recording.

Pronunciations fixed for his lines: the Latin (`nomine`, `Patris`, `Filii`,
`Spiritus`, `Sancti`, `impios`, `interficio`, `carnifex`, given church
pronunciation), `venators`, `Slugshot`, `liches`, `wreathed`. "Venator"
itself is read "VEN-uh-ter", which is how most of the cast says it.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `priest_enemy_tengu_flies_away_03`: "And so the gargoyle flies away like the craven huntress she is." | Stern judgement at speaking level. Of eleven calm clips auditioned this one kept his voice best (0.76; his real clips score 0.78 against each other, the sermon-like hero-select lines only 0.64 to 0.67). |
| `!` | `priest_enemy_shiv_unkillable_02` + `priest_kill_bebop_02`, joined: "Damn you Shiv, die! I'll pray for Shelly Fisher, Bebop." | Wrath, then the prayer for the man inside the robot: both halves of him. Closest of thirteen to his real exclamations and the best at keeping his voice (0.73). |
| `!!` / ALL CAPS | `priest_use_power2_03` + `priest_kill_chrono_03`, joined: "I fear nothing! I stopped the Time Thief." | The loudest result that still sounded like him. "Let the fire claim them! The fire will claim you!" was louder still (+2.15) but scored 0.53, below what another hero scores against him. |
| Pause between sentences | 0.39 s inserted | Gives 0.69 s between sentences, his own full stop. |
| Comma retries | 2 | A sentence with a comma is made three times over, all at once, and the first take with the most pauses is kept. Missed commas went from 6 to 4 of 28. Three takes made together take about 40% longer than one. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero priest`), against the same
measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.08 s | 0.06 s |
| Silence at a comma | 0.32 s | 0.06 s |
| Silence at a full stop | 0.69 s | 0.69 s |
| Commas that came out under 0.1 s | 4 of 28 | |
| Arousal of "." lines | -0.58 | -0.26 |
| Arousal of "!" lines | +1.01 | +0.80 |
| Arousal of "!!" / CAPS lines | +1.92 | +2.57 (his most forceful) |
| "!" more forceful than the same words with "." | 23 of 24 pairs | |
| Glitched takes | 1 of 84 | |
| Speaker similarity | 0.749 | 0.777 (Rat King scores 0.635 against him) |
| Words a speech recogniser got wrong | 4% | |

The three levels are further apart than for any hero before him, and "!!"
is a real shout. By level, similarity is 0.76 on plain lines, 0.75 on "!"
and 0.67 on "!!"; his real recordings score 0.76 calm, 0.77 forceful and
0.70 shouted, so each setting is about as close to his voice as he is
himself at that level.

A typed comma is a longer pause than he would make (0.32 s; he talks
through his). Four are still swallowed, two of them in the list "Billy,
Haze, Abrams,".

## Not verified

Nobody has listened to this voice yet. Whether the Irish accent came
through is not something these figures can say; the low word error rate
only says a recogniser understood him. Plain lines come out calmer than
his average (-0.58 against -0.26), and in the audition the ordinary
reference spoke slower than he does (12.9 letters per second against 16.1).
His voice is the least consistent of the cast to the similarity model (his
own clips score 0.78 against each other, the lowest ceiling so far), so
that score separates him from another hero by less than it does for the
others.

# Shiv (`shiv`)

Voice actor: Greg Chun, per the wiki (he also voices Pocket). Sources:
deadlock.wiki pages *Shiv*, *Shiv/Lore* and *Shiv/Quotes*, the game's subtitle
file and hero biography, and measurement of his 1,536 subtitled recordings (44
minutes).

## Who he is

A monster hunter of The Baxter Society whose "less polished nature and
criminal past make some of the more traditional members of the Society wary"
(the game's biography). The wiki describes an ex-biker: cocky and sardonic,
proud of his pompadour, fond of knives and bourbon, and loyal to the Society
that took him in.

## How he talks

- **Tone**: a cocky drawl with a smirk in it: "Take one out. Fix my hair. Take
  out another one." When the rage comes (it is his mechanic in the game) he is
  loud and enjoying himself.
- **Accent**: none noted by the wiki.
- **Pace**: 15.0 letters per second, with 0.06 s at a comma and 0.62 s at a
  full stop. The swagger is in the pauses.
- **Range**: his usual exclamation is +0.79, the top tenth are at +2.00 and
  the most forceful line is +3.01.

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"standin"** (3). His subjects are his hair, his knives and the
Society: "Lady. Everyone likes my hair!", "Please. I wake up looking this
pretty!"

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `shiv_kill_astro_03`: "Don't worry Holliday, when this is over I'll kill The Troubadour on your behalf." | Cocky and easy. Third of fifteen in the audition (0.54; the best 0.49). The audition's pick, "The Baxter Society saved my life. and now I'm gonna save yours.", is him in earnest; with it plain chat came out as forceful as his "!" (+0.08 against -0.27 for his recordings) and only 20 of 24 exclaimed lines were louder than their plain twins. |
| `!` | `shiv_upgrade_power4_08` + `shiv_angry_03`, joined: "Time to tap into my baser instincts! Get out of here with that trash!" | The rage. Fifth of sixteen (0.90; the best 0.56). The audition's pick is a grievance ("I've changed. But you're the same sick bastard you've always been Drifter!"). |
| `!!` / ALL CAPS | `shiv_match_start_ghost_shiv_convo03_04` + `shiv_upgrade_power4_09`, joined: "Wait till you see me stab something! I'll show 'em the tricks of the trade!" | Bloodthirsty glee. One of only two candidates of sixteen that produced a real shout (+1.98; the audition's pick gave +1.08, and with it "Get out of my lane!!" was heard as "DERMALLY!"). It also scored least like him (0.55). |
| Pause between sentences | 0.40 s inserted | Gives 0.62 s between sentences; his own full stop is 0.62 s. |
| Comma retries | 2 | A sentence with a comma is made 3 times at once and the take with the most pauses is kept. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero shiv --name final`), against
the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 13.8 letters/s plain, 14.0 exclaimed | 15.0 letters/s |
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.24 s | 0.06 s |
| Silence at a full stop | 0.62 s | 0.62 s |
| Commas that came out under 0.1 s | 6 of 26 | |
| Arousal of "." lines | -0.50 | -0.27 |
| Arousal of "!" lines | +1.25 | +0.79 |
| Arousal of "!!" / CAPS lines | +2.10 | +3.01 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 3 of 84 | |
| Speaker similarity | 0.711 | 0.831 (another hero scores 0.687) |
| Words a speech recogniser got wrong | 8% | 8% (of 333 words in 50 recordings) |

The three levels are in order, which the audition's own picks did not manage.
The three glitched takes each had a rushed stretch; most heroes have none or
one.

## Not verified

Nobody has listened to this voice. Check first whether it sounds like him at
all: the similarity figure is the weakest of the heroes trained with him
against what his real recordings score. Then check the shout, which measures
loud and in the audition scored at the level a different speaker does (0.55),
and whether plain chat keeps his swagger at that calm a level.

# Seven (`gigawatt`)

Voice actor: Oliver Vaquer, per the wiki. Sources: deadlock.wiki pages
*Seven*, *Seven/Lore* and *Seven/Quotes*, the game's subtitle file and hero
biography, and measurement of his 1,997 subtitled recordings (74 minutes).

## Who he is

A megalomaniac occultist. The game's biography: the government made rules for
the supernatural, "But rules and laws are for lesser men. Men with
limitations. Men who were not Seven." He was held in Lost Whisper, "an
oubliette for the most dangerous of occultists", and on the night of his
execution the wards of seven nations failed: "He laughed as he tore himself
free from his bondage." The wiki describes him as intelligent, eloquent and
contemptuous, with a deep sense of his own importance; he snaps when
disrespected, enjoys being feared, and wants to become a god.

## How he talks

- **Tone**: cold, measured disdain. He speaks in finished sentences, slowly,
  and lets the insult arrive at the end: "Good. Then you haven't outlived your
  usefulness.", "Heavens no. I'm interested in becoming a god not playing
  one."
- **Accent**: none noted by the wiki.
- **Pace**: 13.3 letters per second, with 0.08 s at a comma and 0.76 s at a
  full stop. One of the slowest talkers in the cast: long, deliberate lines.
- **Range**: his usual exclamation is +0.54, the top tenth are at +1.31 and
  the most forceful line is +2.26.

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"worm"** (3), **"oppose"** (3), **"minded"** (3). Himself:
"And once again. I am the Omega!", "Be, honored, to die at my hand.", "The O,
S I C. will, never stop me.", "Never compare yourself to me again. worm!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `gigawatt_match_start_frank_gigawatt_convo01_03`: "Heavens no. I'm interested in becoming a god not playing one." | The megalomaniac at his most measured. Fifth of fourteen in the audition (0.58; the best 0.33). The first, "This city suits me. and it will be mine.", is as much him, but measured in full a recogniser lost half as many words again with it (15% against 9%), so intelligibility decided. |
| `!` | `gigawatt_use_silencer_03`: "Their abilities will be, useless!" | Imperious, and the only clip found that reliably makes "!" louder than "." for him. The audition's first choice of twenty ("Never compare yourself to me again. worm!") was measured in full and left the two levels the same (+0.03 against -0.04). |
| `!!` / ALL CAPS | `gigawatt_use_silencer_03`: "Their abilities will be, useless!" | The same clip: first of eighteen as a shout (+1.71). Nothing else he has comes close. |
| Pause between sentences | 0.35 s inserted | Gives 0.76 s between sentences; his own full stop is 0.76 s. |
| Comma retries | 2 | A sentence with a comma is made 3 times over, all at once, and the take with the most pauses is kept. |
| Prosody half | 30 epochs | After the usual 15 it was the least fitted of the whole cast (its top three guesses held the right next sound 53% of the time; the others' 60 to 71%) and a recogniser got 23% of his words wrong. Twice as long took that to 82% and 10 to 15%. Set as `gpt_epochs` in `config/heroes.yaml`, so `dlv-train --hero gigawatt` does it again. |
| Sampling | temperature 0.8, top_k 10 | Picking each next sound more cautiously steadied him further: fewer swapped words, plain lines at his own level, fewer skipped commas. Lower still (0.7, 8) cut words off. |
| Speed | 0.92 | The "!" clip makes short lines quick: 16.8 letters a second, where he speaks at 13.3. No other clip raises his voice, so everything is slowed a little instead. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero gigawatt --name final`),
against the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 12.3 letters/s plain, 15.6 exclaimed | 13.3 letters/s |
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.23 s | 0.08 s |
| Silence at a full stop | 0.76 s | 0.76 s |
| Commas that came out under 0.1 s | 7 of 28 | |
| Arousal of "." lines | -0.19 | -0.20 |
| Arousal of "!" lines | +1.22 | +0.54 |
| Arousal of "!!" / CAPS lines | +1.44 | +2.26 (the most forceful) |
| "!" more forceful than the same words with "." | 23 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.760 | 0.860 (another hero scores 0.348) |
| Words a speech recogniser got wrong | 10% | 5% (of 291 words in 50 recordings) |

The weakest voice of the batch, and the one that took the most work. Levels,
pace on plain lines and pauses are his. What is not: a recogniser gets 10% of
his synthesised words wrong and 5% of his real ones ("crumbum" became
"problem", "urn" became "air"), and exclaimed lines are still quick (15.6
letters a second against his 13.3). One test sentence is a special case: after
his "!" clip, which begins "Their abilities", "The rats are coming for you!"
came out as "Well, that's not coming for you!" every time, which is two of the
21 lines.

## Not verified

Nobody has listened to this voice, and this is the one that most needs it.
Expect some slurred or swapped words, more than any other hero here, and "!"
lines that hurry. If it is not good enough, the next things to try are a
second "!" clip built from two of his slower lines, or training his prosody
half on only his slower lines (`train_slowest`), as was done for Vyper.

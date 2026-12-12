# Mo & Krill (`krill`)

Voice actor: not credited on the wiki. Only Krill talks; Mo, the mole he
rides, grunts. Sources: deadlock.wiki pages *Mo & Krill*, *Mo & Krill/Lore*
and *Mo & Krill/Quotes*, the game's subtitle file and hero biography, and
measurement of their 1,779 subtitled recordings (61 minutes).

## Who they are

"Members of The Tunnel Rats, a group that help facilitate illicit trade and
commerce between the boroughs thanks to a network of underground tunnels" (the
game's biography); when a gang abuses the tunnels, "Mo and Krill step in and
remind the city what happens to those who disrespect their hospitality". Krill
is the small one who does the talking, and the wiki describes him as polite,
quick-witted, intelligent and respectful, always with a deal to propose, and
an author with a memoir in progress. He says "we" for the pair and calls Mo
"Maurice".

## How they talk

- **Tone**: a courteous, articulate little wheeler-dealer: "He does the
  digging, I do the talking. We tried it the other way but, it didn't work.",
  "We can help but. the rate will be higher." Bravado when it is Mo who will
  be doing the fighting.
- **Accent**: none noted by the wiki.
- **Pace**: 15.2 letters per second, with 0.08 s at a comma and 0.62 s at a
  full stop.
- **Range**: their usual exclamation is +0.85, the top tenth are at +1.85 and
  the most forceful line is +2.69. He gets properly loud when things go wrong
  ("They're cheating. That's what's happening they're cheating!").

## Catch phrases and signature words

Words that are mostly theirs, counted against the whole cast (number of their
lines in brackets): **"maurice"** (53), **"momo"** (10), **"urn"** (5),
**"digging"** (4), **"claws"** (3), **"tunnels"** (4), **"bridge"** (4),
**"maul"** (3), **"alas"** (3), **"privilege"** (3), **"collect"** (3).
Maurice, and "we": "Alright Maurice here's the plan. I hold 'em down. you maul
them.", "Once we get our hands on 'em. and by we I mean Maurice. they're done
for.", "Sorry, but we're not cat people. Come to think of it we're not even
people.", "New York belongs to, us!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `krill_kill_nano_06`: "Sorry, but we're not cat people. Come to think of it we're not even people." | Krill in one breath: polite, quick, pleased with his own joke. Chosen from the wiki's description and then first of eighteen in the audition (0.21), with the best voice match (0.83). |
| `!` | `krill_upgrade_power3_06` + `krill_use_power3_02`, joined: "Who cares if it's not fair it works! Here's sand in your eye!" | Scrappy bravado. Second of nineteen (0.44 against 0.37). The first is him offering his memoir ("If you would be willing to take a. look at my manuscript!"): very Krill, but eager, not fierce. |
| `!!` / ALL CAPS | `krill_killstreak_high_02` + `krill_use_power1_10`, joined: "New York belongs to, us! Were not dyin' today!" | Bravado for the pair of them. Chosen for the character and first of eighteen in the audition as a shout (+1.84). |
| Pause between sentences | 0.33 s inserted | Gives 0.62 s between sentences; their own full stop is 0.62 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero krill --name final`), against
the same measurements on their real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 13.6 letters/s plain, 15.2 exclaimed | 15.2 letters/s |
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.44 s | 0.08 s |
| Silence at a full stop | 0.62 s | 0.62 s |
| Commas that came out under 0.1 s | 5 of 28 | |
| Arousal of "." lines | -0.11 | -0.30 |
| Arousal of "!" lines | +1.01 | +0.85 |
| Arousal of "!!" / CAPS lines | +1.63 | +2.69 (the most forceful) |
| "!" more forceful than the same words with "." | 22 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.780 | 0.822 (another hero scores 0.684) |
| Words a speech recogniser got wrong | 1% | 4% (of 325 words in 50 recordings) |

The clearest of the new voices: a recogniser gets 1% of the words wrong, fewer
than on his real recordings. Plain chat is at his slower lines' pace and
exclaimed chat exactly at his median. Plain lines are a little livelier than
his recordings (-0.11 against -0.30), and two of 24 exclaimed lines were no
louder than their plain twins. A comma gets a long pause (0.44 s; he barely
pauses at one).

## Not verified

Nobody has listened to this voice. Check the commas first: nearly half a
second at each may make him sound hesitant where he should sound glib. Mo does
not speak, so nothing of Mo is here.

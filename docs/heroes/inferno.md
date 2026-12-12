# Infernus (`inferno`)

Voice actor: Phil Morris, per the wiki. Sources: deadlock.wiki pages
*Infernus*, *Infernus/Lore* and *Infernus/Quotes*, the game's subtitle file
and hero biography, and measurement of his 1,798 subtitled recordings (51
minutes).

## Who he is

A bartender. The wiki: a second-generation immigrant from Ixia, raised in New
York, with "a troubled and intense youth" and "a rash of organized crime as a
teenager", who "found himself tending a bar in his adulthood and learning to
calm his intense emotions". The game's biography puts the youth more plainly
("no small amount of arson, murder, and evidence disposal. But that was
then.") and the present: "He's happy working at a bar with good live music,
and talking to interesting people." He is in the ritual to save the bar,
Jezebel's. Friends call him Fern.

## How he talks

- **Tone**: laid-back and warm: a man who talks to strangers for a living. He
  gives advice, makes the offer of a drink, and admits what he used to be
  without drama ("Old me. woulda jumped at the chance. but I'm wiser now.").
- **Accent**: none noted by the wiki; New York in his phrasing ("ain't no
  amount of money", "same shit'll happen").
- **Pace**: 18.1 letters per second, with 0.06 s at a comma and 0.82 s at a
  full stop. A quick, easy talker with a long full stop: he finishes a thought
  and lets it land.
- **Range**: his usual exclamation is +1.08, the top tenth are at +1.93 and
  the most forceful line is +2.77. When the fire comes out he is properly
  loud.

## Catch phrases and signature words

Words that are mostly his, counted against the whole cast (number of his lines
in brackets): **"hank"** (6), **"bureau"** (3), **"alchemy"** (3), **"spark"**
(3), **"ash"** (3). The bar and the fire: "If you need a drink after the
ritual, you know where to find me.", "Brother. if you don't take her to
Jezebel's. I will take it as a personal insult.", "I'll set a fire, like New
York's never seen!", "Everything. starts with a spark!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `inferno_match_start_inferno_mirage_convo01_02`: "Brother. if you don't take her to Jezebel's. I will take it as a personal insult." | The bartender talking up his bar: friendly, unhurried, pauses where the commas are. It tied with the audition's first choice (0.49 each, of sixteen) and, unlike that one, kept a pause at commas (0.52 s against 0.19 s). |
| `!` | `inferno_upgrade_power3_09` + `inferno_use_phantom_strike_02`, joined: "I'll set a fire, like New York's never seen! No one escapes!" | Fired up but still cool. Chosen for the character and also the audition's first (0.53). |
| `!!` / ALL CAPS | `inferno_use_power4_06` + `inferno_desperation_power2_03`, joined: "Turn them to ashes! You're not killing me!" | The fire let loose. The audition's pick was louder (+2.52 against +1.81) but is a complaint and a warning ("I need to get my shit together! Vindicta's taking shots!") and sounded less like him (0.60 against 0.64). |
| Pause between sentences | 0.60 s inserted | Gives 0.82 s between sentences; his own full stop is 0.82 s. |
| Comma retries | 2 | A sentence with a comma is made 3 times over, all at once, and the take with the most pauses is kept. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero inferno --name final`),
against the same measurements on his real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 18.6 letters/s plain, 18.2 exclaimed | 18.1 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.33 s | 0.06 s |
| Silence at a full stop | 0.82 s | 0.82 s |
| Commas that came out under 0.1 s | 10 of 28 | |
| Arousal of "." lines | -0.47 | -0.35 |
| Arousal of "!" lines | +0.86 | +1.08 |
| Arousal of "!!" / CAPS lines | +1.81 | +2.77 (the most forceful) |
| "!" more forceful than the same words with "." | 23 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.699 | 0.764 (another hero scores 0.599) |
| Words a speech recogniser got wrong | 4% | 8% (of 301 words in 50 recordings) |

Pace, the full stop and all three levels sit where his recordings do; plain
chat is a shade quicker than his median (18.6 against 18.1 letters a second),
which is within what two runs of the same test differ by. A third of commas
still pass without a pause, as they do when he talks.

## Not verified

Nobody has listened to this voice. Check that plain chat sounds relaxed and
not merely quick: he is one of the fastest talkers in the cast and the model
keeps up with him. Speaker similarity is the lowest of this batch against its
ceiling (0.70 against 0.76), so also check that it sounds like him.

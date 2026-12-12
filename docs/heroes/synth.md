# Pocket (`synth`)

Voice actor: Greg Chun, per the wiki (he also voices Shiv). Sources:
deadlock.wiki pages *Pocket*, *Pocket/Lore* and *Pocket/Quotes*, the game's
subtitle file and hero biography, and measurement of their 1,470 subtitled
recordings (34 minutes).

## Who they are

Arin Fairfax, "the eldest heir to Fairfax Industries", who "has been living in
hiding for the past 5 years after being shot and left for dead on their 18th
birthday" (the game's biography). They took the name Pocket to stay hidden and
"to forge their own identity separate from their parents". The wiki describes
them as not talkative: they push people away, are sad and angry, gruff on the
outside and soft-spoken with the few they trust, with a cheeky side. They hate
violence, are horrified by what their own power does, and dislike being
treated as a kid.

## How they talk

- **Tone**: quiet and guarded, a little sullen. Regret more than threat: "I
  wish there was another way. but my father gave me no choice.", "I never
  wanted to spread misery. but it looks like today I have to."
- **Accent**: none noted by the wiki.
- **Pace**: 18.4 letters per second, with 0.06 s at a comma and 0.83 s at a
  full stop. A fast, clipped talker with a long full stop; short lines (34
  minutes in all).
- **Range**: their usual exclamation is +0.76, the top tenth are at +2.08 and
  the most forceful line is +3.25. Their loud lines are strained, not boastful
  ("It's the spirits killing them. not me!").

## Catch phrases and signature words

Their father and the company: "I am the rightful heir of Fairfax Industries
and it will be mine.", "I'm a Fairfax. I can handle the pressure!", "There has
to be a better way than violence!"

Typing one of the recorded lines plays the recording.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `synth_kill_punkgoat_05`: "We have the same goals it's a shame we couldn't work together." | Quiet and guarded. Third of the calm candidates (0.64; the best 0.16) but the closest to their voice (0.82). The audition's pick ("...you're just another rich asshole.") is their cheeky side, and with it plain chat came out livelier than they are (-0.03 against -0.24). |
| `!` | `synth_kill_haze_01`: "The government was never going to stop Fairfax Industries. but I can." | Resolve, about their father's company. The audition's first choice (0.66; the next scored 1.26). |
| `!!` / ALL CAPS | `synth_kill_trapper_04` + `synth_last_one_standing_02`, joined: "I wish it didn't have to be like this! I'm a Fairfax. I can handle the pressure!" | Strained, not boastful. The loudest of the candidates (+1.99); the audition's pick for this level was the "!" clip again, which gave a shout no louder than "!". |
| Pause between sentences | 0.58 s inserted | Gives 0.85 s between sentences; their own full stop is 0.83 s. |
| Comma retries | 2 | A sentence with a comma is made 3 times over, all at once, and the take with the most pauses is kept. |
| Speed | 0.93 | With the audition's clips the model spoke at 19.3 letters a second, quicker than their own 18.4. Slowed to their pace; pauses stretch with it. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero synth --name final`), against
the same measurements on their real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 17.4 letters/s plain, 18.9 exclaimed | 18.4 letters/s |
| Silence where nothing is written | 0.04 s | 0.04 s |
| Silence at a comma | 0.17 s | 0.06 s |
| Silence at a full stop | 0.85 s | 0.83 s |
| Commas that came out under 0.1 s | 13 of 28 | |
| Arousal of "." lines | -0.58 | -0.24 |
| Arousal of "!" lines | +0.86 | +0.76 |
| Arousal of "!!" / CAPS lines | +2.13 | +3.25 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.738 | 0.807 (another hero scores 0.550) |
| Words a speech recogniser got wrong | 3% | 2% (of 322 words in 50 recordings) |

Plain lines come out quieter than their recordings (-0.58 against -0.24), by
choice of the reference clip: the wiki describes Pocket as quiet and guarded.
The shout is the strongest of the batch (+2.13). Half the commas pass without
a pause (13 of 28, with retries on); Pocket does not pause at commas either.

## Not verified

Nobody has listened to this voice. Check that plain chat is quiet and not
lifeless, and whether the slow-down (0.93) is right: plain lines are now a
little under their pace (17.4 against 18.4) so that exclaimed ones are not
over it (18.9). The shout sounds least like them (the audition scored it 0.58,
where another hero's voice scores about 0.6): it may be loud by not being
Pocket.

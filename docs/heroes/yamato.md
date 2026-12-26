# Yamato (`yamato`)

Voice actor: not credited on the wiki, which notes she was recast with a
native Japanese speaker. Sources: deadlock.wiki pages
*Yamato*, *Yamato/Lore* and *Yamato/Quotes*, the game's subtitle file and hero
biography, and measurement of her 1,216 subtitled recordings (28 minutes).

## Who she is

The head of the Seventh Moon, a Japanese crime family, who took her dead
brother's name on arriving in America. The wiki describes her as ruthless,
cruel and proud, frightening to the rest of the cast, with respect for elders
and for skill.

## How she talks

- **Tone**: cold and curt, in short declarative threats ("Be quiet. or I will butcher you like you butcher my language.").
- **Accent**: Japanese. 532 of her recordings (20 minutes: her kills, abilities and ultimate) are in Japanese and subtitled only "Speaks Japanese"; the other 1,216 are in English with her accent, and only those were trained on, because the Japanese ones have no transcript.
- **Pace**: 16.1 letters per second, 0.06 s at a comma, 0.59 s at a full stop.
- **Range**: usual exclamation +0.66, top tenth +1.74, most forceful line +2.95. Her long and loud lines are the Japanese ones. In English she has 21 lines of three seconds or more outside the pings, all calm talk (19 are from the conversations before a match), and her loudest English lines are about a second long ("Shut up.").

## Catch phrases and signature words

Contempt: "Then that sword is useless.", "Stay
out of my head dreamwalker."

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `yamato_match_start_yamato_lash_convo03_04` + `yamato_match_start_yamato_punkgoat_convo01_03`, joined: "I will throw acid in your face. And yet you are still stupid." | Two threats, said flatly, matching the wiki's description. The audition's first choice of eleven (0.43), with the best voice match of them (0.84). |
| `!` | `yamato_enemy_atlas_unkillable_02` + `yamato_ally_atlas_big_stun_02`, joined: "Help me kill the Ixian! Follow the Ixian to battle!" | An order. The audition's first choice of eighteen (0.43). |
| `!!` / ALL CAPS | `yamato_kill_punkgoat_02` + `yamato_enemy_shiv_unkillable_02` + `yamato_enemy_atlas_unkillable_02`, joined: "Shut up! Help me kill Shiv! Help me kill the Ixian!" | Contempt, then orders, matching the wiki's description. The audition used its "!" clips again, which left "!!" level with "!" in the full check (+0.83 and +0.81); these reach +1.47. One other set was louder (+1.87; "Help me kill Shiv! Stay away from Geist! Don't let Warden get close!") but is three warnings, and matched her voice less on shouted lines (0.67 against 0.70). |
| Pause between sentences | 0.30 s inserted | Gives 0.56 s between sentences; her own full stop is 0.59 s. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero yamato --name final`), against
the same measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Pace, one-sentence lines | 14.8 letters/s plain, 16.9 exclaimed | 16.1 letters/s |
| Silence where nothing is written | 0.06 s | 0.06 s |
| Silence at a comma | 0.20 s | 0.06 s |
| Silence at a full stop | 0.56 s | 0.59 s |
| Commas that came out under 0.1 s | 2 of 26 | |
| Arousal of "." lines | -0.32 | -0.34 |
| Arousal of "!" lines | +0.74 | +0.66 |
| Arousal of "!!" / CAPS lines | +1.47 | +2.95 (the most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 3 of 84 | |
| Speaker similarity | 0.749 | 0.894 (another hero scores 0.598) |
| Words a speech recogniser got wrong | 9% | 10% (of 263 words in 50 recordings) |

The model talks slowly whatever clip it imitates (13.0 letters a second on
plain lines at full speed, where three quarters of her own lines are faster
than 14.7), so it is sped up 15%. Plain chat is then at the pace of her slower
lines.

Three takes of 84 have a three-word run a little faster than she ever speaks (about 26 letters a second against a limit of 24.9: "they're
pushing the", "I got the"). At a 20% speed-up there were six, so 15% is as far
as this voice goes.

## Not verified

Nobody has listened to this voice, and nothing here measures whether her
accent came through. The three fast runs may sound rushed. Her most forceful
lines are in Japanese and were not trained on, so "!!" at +1.47 is half of her
most forceful line (+2.95). Voice match is 0.75 against 0.89, the widest gap
of the new heroes; the real clips it is compared with include ones that were
trained on, because few of her held-out English clips are long enough. A
message typed in Japanese is not spoken: the voice knows English text only.

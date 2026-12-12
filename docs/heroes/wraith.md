# Wraith (`wraith`)

Voice actor: not credited on the wiki (which notes she has been through
four designs and voice actors). Sources: deadlock.wiki pages *Wraith*,
*Wraith/Lore* and *Wraith/Quotes*, the game's subtitle file, and
measurement of her 1,679 subtitled recordings (44 minutes).

## Who she is

A casino owner and the head of a criminal organisation she built herself,
"as open a secret as it comes" and kept out of court by bribes and
blackmail. Her business is the marker: she gambles with people until they
owe her. She is in the ritual for money, kept simple to avoid loopholes.
The wiki: "charming", with "no qualms with manipulating people", and
ruthless about debts even with friends. She calls herself "a degenerate
gambler" because the nerves make her feel alive, offers her team side
bets, runs a weekly poker game half the cast plays in, and has four
mechanical arms because she is "a busy lady".

## How she talks

- **Tone**: easy, amused, confident; a host working the room. She makes
  threats sound like friendly advice and treats everything as a wager.
- **Accent**: none noted by the wiki.
- **Pace**: the fastest talker of the fifteen, 17.3 letters per second,
  with nothing at a comma (0.06 s) and a 0.52 s full stop.
- **Range**: level most of the time and very loud when it goes wrong: her
  usual exclamation is +0.78, the top tenth are at +2.03, and her loudest
  line (+2.88) is the highest of the cast. The loud ones are short.

## Catch phrases and signature words

Counted against the rest of the cast: **"gambling"** ("You a gambling
woman?"), bets of every kind (**"Wanna make any side bets?"**, **"You can
bet on me."**), **"no one is..."** ("No one is better than me. No one."),
**"if you think..."**, **"trick"** / **"tricks"** (her cards), **"I
mean"**, **"fun"**, **"great"**, **"boys"**, **"appreciate"**, and
**"Fern"**, her name for Infernus. The wiki's pick: "If you think crime
doesn't pay, you are outrageously bad at crime."

Typing one of her recorded lines plays the recording.

Pronunciations fixed for her lines: `oo`, `euch` and `pff` (interjections
the front end spelled out), `incentivize`, `fight'll`.

## What that became in the mod

| Setting | Clip | Why |
|---|---|---|
| Ordinary sentences | `wraith_match_start_gigawatt_wraith_convo01_03`: "I think you're on the run and desperate and might need 50 bucks." | Her business in one sentence: sizing someone up and offering a loan. The audition ranked it second; its pick ("Not gonna lie, I was making fun of the bow until I saw you use it.") came out livelier than she is (-0.13 against her -0.38), this one calmer (-0.56), with a longer comma and the better voice match (0.81 against 0.78). Both were measured in full. |
| `!` | `wraith_enemy_bebop_kill_mid_laser_02` + `wraith_ally_atlas_unkillable_01`, joined: "All you did was make yourself a target... You just can't stop that guy..." | Best of the loud candidates at keeping her pace and commas. |
| `!!` / ALL CAPS | `wraith_use_power3_08` + `wraith_angry_09` + `wraith_enemy_krill_grabbed_03`, joined: "Don't stop firing! This is absurd! Shoot the damn mole!" | Her loudest lines are a second and a half long, so three are joined. The audition's own pick left "!!" quieter than "!" (+0.36 against +1.01); a pair of two-second lines gave +1.19; this gives +1.78. |
| Pause between sentences | 0.34 s inserted | Gives 0.52 s between sentences, her own full stop. |
| Comma retries | 2 | A sentence with a comma is made three times over, all at once, and the first take with the most pauses is kept. Missed commas went from 10 to 7 of 28. Three takes made together take about 40% longer than one. |

## Measured result

84 takes of 21 test sentences (`dlv-eval --hero wraith`), against the same
measurements on her real recordings:

| | Synthesised | Real recordings |
|---|---|---|
| Silence where nothing is written | 0.06 s | 0.04 s |
| Silence at a comma | 0.24 s | 0.06 s |
| Silence at a full stop | 0.52 s | 0.52 s |
| Commas that came out under 0.1 s | 7 of 28 | |
| Arousal of "." lines | -0.56 | -0.38 |
| Arousal of "!" lines | +1.01 | +0.78 |
| Arousal of "!!" / CAPS lines | +1.78 | +2.88 (her most forceful) |
| "!" more forceful than the same words with "." | 24 of 24 pairs | |
| Glitched takes | 0 of 84 | |
| Speaker similarity | 0.764 | 0.805 (Rat King scores 0.527 against her) |
| Words a speech recogniser got wrong | 5% | |

With Dynamo's, her commas are the weakest after Drifter's: a quarter still
vanish with retries on, four in the list "Billy, Haze, Abrams," and three
in "Listen, crumbum, I ain't asking twice."

By level, similarity is 0.81 on plain lines, 0.72 on "!" and 0.62 on "!!";
her real recordings score 0.82, 0.79 and 0.67. Her plain voice is as close
as her own recordings are to each other.

## Not verified

Nobody has listened to this voice yet. The shout is the part to check: it
is built from three clips of a second and a half, the kind of reference
that did nothing for Vyper, and although it measures loud (+1.78) it is
also where she sounds least like herself (0.62). The three levels are
further apart than she is: calmer than her on plain lines, hotter on "!".

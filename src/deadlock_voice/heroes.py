"""The heroes you can chat as, and what shapes each one's delivery.

Keyed by codename, the name the game files use (`sounds/vo/<codename>/`).

    name                 shown in the chat page
    default_reference    clip imitated for ordinary sentences
    forceful_reference   ... for "!"                 a raised voice
    shouted_reference    ... for "!!" or ALL CAPS    a full shout
                         (any of the three may be a list of clip ids, which
                         are played back to back as one reference: several
                         short shouts make one that is long enough to use)
    sentence_pause       seconds of silence inserted between sentences
    laugh                a recorded laugh played when the message laughs
                         ("hahaha", "lol"); without one, laughs are synthesised

Reference clips are chosen by measured arousal (data/dataset/<hero>/labels.json;
`dlv-eval --audition` tries the candidates) and then checked with `dlv-eval`.
Output comes out calmer than its reference, so each clip sits above the level
it is meant to produce. The number before each clip's text is its arousal:
0 is the hero's average, +1 one standard deviation more forceful.

`sentence_pause` is set so that the gap at a full stop matches the hero's own
(measured by `dlv-eval`, which prints the value to use).

docs/heroes/<codename>.md records who each hero is and why these were chosen.
"""

HEROES: dict[str, dict] = {
    "ratking": {
        "name": "Rat King",
        # -0.31: "Look on the bright side Talon. you lived long enough to be killed by a king."
        "default_reference": "ratking_kill_orion_01",
        # +1.18: "I'm throwin' these bad boys all night!"
        "forceful_reference": "ratking_use_power2_09",
        # +2.11: "I'm leading the charge baby!"
        "shouted_reference": "ratking_use_power4_15",
        "sentence_pause": 0.22,
    },
}

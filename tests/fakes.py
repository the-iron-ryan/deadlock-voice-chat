"""Stand-ins for the installer's tests: a PC that was looked at, and an installation that is only replayed."""
from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from deadlock_voice import gpu, wizard
from deadlock_voice.heroes import HEROES

GB: int = 2**30

BEGINNING: bytes = b"""
== Speech engine
Graphics card: GeForce RTX 4070, 12 GB
== 1/4 GPT-SoVITS
== 2/4 Python packages
  torch==2.15.0+cu132; a few GB the first time
== 3/4 Base models (about 1.8 GB)
== 4/4 Check
ok

== Voices
Release v2 of the-iron-ryan/deadlock-voice-chat
  Abrams         downloaded (328 MB)
\rgpt.ckpt:  41%|#####       | 64.0M/155M [00:03<00:04, 21.3MB/s]\rgpt.ckpt: 100%|############| 155M/155M [00:07<00:00, 21.3MB/s]
  Haze           downloaded (328 MB)
"""
END: bytes = b"""
== Heroes' lines from the game
[1/2] Abrams: 1700 lines
[2/2] Haze: 1650 lines

== Add-on
Built data/addon/dlv_chat.vpk

== Starting with the game
Installed deadlock-voice.service

== What is installed
Add-on: installed for game build 6913
Voices: 2 (Abrams, Haze)
"""


def facts(**changes: Any) -> wizard.Facts:
    """A Windows PC with a 12 GB card and nothing installed, unless `changes` say otherwise."""
    found = wizard.Facts(system="Windows 11", card=gpu.Card("nvidia", "NVIDIA GeForce RTX 4070", 12282 * 2**20, 0),
                         ram=32 * GB, free=int(212e9),
                         game_dir=Path("C:/Program Files (x86)/Steam/steamapps/common/Deadlock/game/citadel"),
                         states=dict.fromkeys(HEROES, "missing"), sizes=dict.fromkeys(HEROES, 328_000_000))
    for name, value in changes.items():
        setattr(found, name, value)
    found.notes = wizard.machine_notes(found)
    return found


class FakeRunner:
    """Replays an installation as wizard.Runner would report it, and waits where it is told to.

    `hold` keeps it in the middle, at the voices, until `go()` or `stop()`;
    `fail` ends it there with an error.
    """

    def __init__(self, arguments: list[str], voices: int, hold: bool = False, fail: bool = False) -> None:
        self.arguments, self.progress = arguments, wizard.Progress(voices)
        self.hold, self.fail, self.stopped = hold, fail, False
        self.code: int | None = None

    def go(self) -> None:
        """Let a held installation carry on to its end."""
        self.hold = False

    def stop(self) -> None:
        """End it where it is, as wizard.Runner.stop does."""
        self.stopped = True

    @property
    def failed_step(self) -> str:
        """The step it stopped in, worked out as wizard.Runner does."""
        return wizard.Runner.failed_step.fget(self)

    def events(self) -> Iterator[wizard.Event | wizard.Done]:
        """Replay the installation's output, ending with a `Done`."""
        for at in range(0, len(BEGINNING), 50):  # in pieces, as a pipe hands it over
            yield from self.progress.feed(BEGINNING[at:at + 50])
        while self.hold and not self.stopped:
            time.sleep(0.01)
        if not (self.fail or self.stopped):
            yield from self.progress.feed(END)
        self.code = 1 if self.fail or self.stopped else 0
        yield wizard.Done(self.code)

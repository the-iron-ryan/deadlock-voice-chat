"""Chat from inside the game: sorted, queued, spoken and played (docs/in-game.md).

The add-on (addon.py) reports every new chat row to the local server. This
decides what to do with each one:

    a typed message from a player whose hero has a voice    spoken, in that voice
    a ping-menu line ("Headed to York")                     left alone: the game speaks those itself
    one of the game's own lines                             left alone
    the same row reported twice                             left alone

and plays the speech on this machine, one message at a time. Only you hear it.
"""

from __future__ import annotations

import collections
import json
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from .heroes import HEROES
from .paths import DATA_DIR

# A message that has waited this long is dropped: the moment has passed.
_STALE_SECONDS = 12.0
# No more than this many wait their turn; the oldest gives way.
_QUEUE = 4
# The chat panel can be on screen twice (each copy reports); one saying counts once.
_REPEAT_SECONDS = 3.0


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def hero_codenames() -> dict[str, str]:
    """{hero's name as the game shows it, lower-case letters only: codename}, for every hero known."""
    names = {codename: info["name"] for codename, info in HEROES.items()}
    terms = DATA_DIR / "game_terms.json"
    if terms.is_file():
        names = {**json.loads(terms.read_text(encoding="utf-8"))["heroes"], **names}
    table = {}
    for codename, name in names.items():
        table[_key(name)] = table[_key(codename)] = codename
        if name.lower().startswith("the "):
            table[_key(name[4:])] = codename
    return table


def play_wav(wav: bytes, volume: int = 100) -> None:
    """Play `wav` on the default sound output and return when it has finished."""
    if not shutil.which("ffplay"):
        raise RuntimeError("ffplay (part of ffmpeg) is needed to play sound")
    subprocess.run(
        ["ffplay", "-nodisp", "-autoexit", "-loglevel", "error", "-volume", str(volume), "-i", "-"],
        input=wav, check=False,
    )


@dataclass
class Line:
    sender: str
    hero: str  # codename
    text: str
    received: float = field(default_factory=time.monotonic)


class GameChat:
    """Takes the add-on's reports and speaks the ones that should be spoken.

    `speak(hero, text)` returns wav bytes; `voiced()` lists the codenames
    that can speak now; `fallback_hero` speaks for a player whose hero is
    not known (the hideout has no top bar to read it from).
    """

    def __init__(self, speak: Callable[[str, str], bytes], voiced: Callable[[], list[str]],
                 fallback_hero: str | None = None, play: Callable[[bytes], None] = play_wav,
                 stale_seconds: float = _STALE_SECONDS):
        self._speak, self._voiced, self._play = speak, voiced, play
        self.fallback_hero = fallback_hero
        self._stale = stale_seconds
        self._codenames = hero_codenames()
        self._seen: set[tuple[str, int]] = set()
        self._said: dict[tuple[str, str], float] = {}
        self._waiting: collections.deque[Line] = collections.deque()
        self._wake = threading.Condition()
        self.recent: collections.deque[dict] = collections.deque(maxlen=50)
        self._worker = threading.Thread(target=self._run, daemon=True)
        self._worker.start()

    def receive(self, session: str, number: int, kind: str, sender: str, hero_name: str,
                text: str, channel: str = "", side: str = "") -> str:
        """Take one reported chat row. Returns what was decided, in a few words."""
        decision = self._decide(session, number, kind, sender, hero_name, text)
        self.recent.append({"at": time.strftime("%H:%M:%S"), "sender": sender, "hero": hero_name,
                            "channel": channel, "side": side, "kind": kind, "text": text,
                            "decision": decision})
        print(f"[game] {sender or '?'} ({hero_name or 'hero unknown'}) [{channel}] {text!r}: {decision}",
              flush=True)
        return decision

    def _decide(self, session: str, number: int, kind: str, sender: str, hero_name: str, text: str) -> str:
        if (session, number) in self._seen:
            return "ignored: reported twice"
        self._seen.add((session, number))
        if kind == "ping":
            return "left alone: a ping-menu line, which the game voices itself"
        if kind != "text":
            return "left alone: not a player's message"
        if not text.strip():
            return "ignored: empty"
        now = time.monotonic()
        said = (sender, text)
        if now - self._said.get(said, -1e9) < _REPEAT_SECONDS:
            return "ignored: reported twice"
        self._said = {k: t for k, t in self._said.items() if now - t < _REPEAT_SECONDS}
        self._said[said] = now

        hero = self._codenames.get(_key(hero_name)) if hero_name else None
        if hero is None:
            if not self.fallback_hero:
                return "not spoken: hero unknown" + (f" ({hero_name!r})" if hero_name else "")
            hero = self.fallback_hero
        if hero not in self._voiced():
            return f"not spoken: no voice for {hero_name or HEROES.get(hero, {}).get('name', hero)}"
        with self._wake:
            dropped = ""
            if len(self._waiting) >= _QUEUE:
                self._waiting.popleft()
                dropped = " (an older message gave way)"
            self._waiting.append(Line(sender, hero, text))
            self._wake.notify()
        return f"queued for {HEROES[hero]['name']}{dropped}"

    def _run(self) -> None:
        while True:
            with self._wake:
                while not self._waiting:
                    self._wake.wait()
                line = self._waiting.popleft()
            if time.monotonic() - line.received > self._stale:
                print(f"[game] dropped, waited too long: {line.text!r}", flush=True)
                continue
            try:
                started = time.monotonic()
                wav = self._speak(line.hero, line.text)
                made = time.monotonic() - started
                self._play(wav)
                print(f"[game] {HEROES[line.hero]['name']} said {line.text!r} "
                      f"({made:.1f} s to make, {time.monotonic() - line.received:.1f} s after it was typed)",
                      flush=True)
            except Exception as error:  # one bad message must not end the listening
                print(f"[game] could not speak {line.text!r}: {error}", flush=True)

    def idle(self) -> bool:
        """True when nothing is waiting (the worker may still be speaking the last line)."""
        with self._wake:
            return not self._waiting

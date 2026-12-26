"""Chat from inside the game: sorted, queued, spoken and played (docs/in-game.md).

The add-on (addon.py) reports every new chat row to the local server. This
decides what to do with each one:

    a typed message from a player whose hero has a voice    spoken, in that voice
    a ping-menu line ("Headed to York")                     left alone: the game speaks those itself
    one of the game's own lines                             left alone
    the same row reported twice                             left alone

and plays the speech on this machine, one message at a time. Only you hear it.

It is built to be heard soon. The speech arrives a sentence at a time and
each sentence is played as it arrives, while the next is still being made;
the next message is made while this one plays; the player is already
running when the first sound is ready. And when the add-on says who is in
the match, their voices are made ready before anyone has typed.
"""

from __future__ import annotations

import array
import collections
import io
import json
import queue
import re
import random
import shutil
import subprocess
import threading
import time
import wave
from dataclasses import dataclass, field
from typing import Callable, Iterable

from .heroes import HEROES, speakers
from .paths import DATA_DIR
from .text import has_words
from .voice import convert_wav

# A message that has waited this long is dropped: the moment has passed.
_STALE_SECONDS = 12.0
# No more than this many wait their turn; the oldest gives way.
_QUEUE = 4
# The chat panel can be on screen twice (each copy reports); one saying counts once.
_REPEAT_SECONDS = 3.0
# Silence between one message and the next when they come back to back.
_BETWEEN_MESSAGES = 0.25

# What the voices are synthesised at. Recordings are converted to it.
PLAY_RATE = 32000
# ffplay takes raw sound 1,024 samples at a time and keeps a part-filled
# packet to itself until the rest arrives. Everything handed to it is
# therefore padded to whole packets, with silence.
_PACKET_BYTES = 2048


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def hero_codenames() -> dict[str, str]:
    """{hero's name as the game shows it, lower-case letters only: codename}, for every hero known."""
    names = {codename: info.get("game_name", info["name"]) for codename, info in HEROES.items()}
    terms = DATA_DIR / "game_terms.json"
    if terms.is_file():
        names = {**json.loads(terms.read_text(encoding="utf-8"))["heroes"], **names}
    table = {}
    for codename, name in names.items():
        table[_key(name)] = table[_key(codename)] = codename
        if name.lower().startswith("the "):
            table[_key(name[4:])] = codename
    return table


def samples_of(wav: bytes, rate: int = PLAY_RATE) -> bytes:
    """The sound in `wav` as bare 16-bit mono samples at `rate`, converted if it is anything else."""
    def read(data: bytes) -> tuple[tuple[int, int, int], bytes]:
        with wave.open(io.BytesIO(data), "rb") as w:
            return (w.getframerate(), w.getnchannels(), w.getsampwidth()), w.readframes(w.getnframes())

    try:
        form, samples = read(wav)
    except wave.Error:  # a kind of wav this module cannot read; ffmpeg can
        form, samples = None, b""
    if form != (rate, 1, 2):
        _, samples = read(convert_wav(wav, rate))
    return samples


def at_volume(samples: bytes, volume: int) -> bytes:
    """16-bit `samples` made quieter: `volume` is 0 (silent) to 100 (as they are)."""
    if volume >= 100:
        return samples
    if volume <= 0:
        return bytes(len(samples))
    values = array.array("h")
    values.frombytes(samples)
    return array.array("h", [int(value * volume / 100) for value in values]).tobytes()


class Speaker:
    """The loudspeaker: one `ffplay` kept running, and fed sound as it is made.

    A player started for each message took 60-100 ms to make its first
    sound; one that is already running takes about 15 ms. Sound is played in
    the order it is handed over.

    `volume` (0 to 100) can be changed at any time, and what is handed over
    from then on is played that loud: the sound is scaled here, and the
    player is left at full.
    """

    def __init__(self, volume: int = 100, rate: int = PLAY_RATE):
        self.volume, self._rate = volume, rate
        self._process: subprocess.Popen | None = None
        self._starting = threading.Lock()
        self._playing = threading.Lock()  # chat and the volume sample come from different threads
        self._ends = 0.0     # when, on the monotonic clock, all that was handed over will have been played
        self._padding = 0.0  # seconds of silence that what was handed over ends with

    def start(self) -> None:
        """Have the player running (a no-op when it is)."""
        with self._starting:
            if self._process is not None and self._process.poll() is None:
                return
            if not shutil.which("ffplay"):
                raise RuntimeError("ffplay (part of ffmpeg) is needed to play sound")
            self._process = subprocess.Popen(
                ["ffplay", "-nodisp", "-autoexit", "-loglevel", "error", "-f", "s16le", "-ar", str(self._rate),
                 # Raw sound needs no looking at before it is played.
                 "-probesize", "32", "-analyzeduration", "0", "-fflags", "nobuffer", "-i", "-"],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            self._ends = self._padding = 0.0

    def play(self, wav: bytes, gap: float = 0.0) -> float:
        """Play `wav` after what is playing, and no sooner than `gap` seconds after that ends.

        Returns when it starts, on the monotonic clock. Comes back once the
        sound is handed over, which waits while more than a couple of
        seconds are still to be played.
        """
        samples = at_volume(samples_of(wav, self._rate), self.volume)
        with self._playing:
            self.start()
            now = time.monotonic()
            silent = self._padding + max(0.0, now - self._ends)
            lead = bytes(2 * int(max(0.0, gap - silent) * self._rate))
            tail = bytes(-(len(lead) + len(samples)) % _PACKET_BYTES)
            starts = max(now, self._ends) + len(lead) / 2 / self._rate
            self._write(lead + samples + tail)
            self._padding = len(tail) / 2 / self._rate
            self._ends = starts + len(samples) / 2 / self._rate + self._padding
            return starts

    def _write(self, sound: bytes) -> None:
        for _ in range(2):
            self.start()
            try:
                self._process.stdin.write(sound)
                self._process.stdin.flush()
                return
            except OSError:  # the player has gone (its output was taken away, say): start another
                self._process.kill()
                self._process.wait()
        raise RuntimeError("the sound player keeps stopping")

    def wait(self) -> None:
        """Return when everything handed over has been played."""
        time.sleep(max(0.0, self._ends - time.monotonic()))

    def close(self) -> None:
        if self._process is not None and self._process.poll() is None:
            self._process.kill()


@dataclass
class Line:
    sender: str
    hero: str  # codename
    text: str
    record: dict  # its entry in GameChat.recent
    received: float = field(default_factory=time.monotonic)


@dataclass
class _Speech:
    """A message on its way out: its sound arrives piece by piece; None marks the end."""

    line: Line
    pieces: queue.Queue = field(default_factory=queue.Queue)
    unwanted: bool = False  # set when it went stale before it could start: stop making it


class GameChat:
    """Takes the add-on's reports and speaks the ones that should be spoken.

    `speak(hero, text)` yields the speech as wavs, to be played one after
    another with `pause(hero)` seconds between them; `voiced()` lists the
    codenames that can speak now; `fallback_hero` speaks for a player whose
    hero is not known. `speaker` plays (see Speaker). `prepare(heroes,
    still_wanted)` is told who is in the match whenever that changes, to make
    their voices ready; it should stop when `still_wanted()` turns false.
    `choose(voices)` picks the voice for one message of a hero who has
    several (see `heroes.speakers`).
    """

    def __init__(self, speak: Callable[[str, str], Iterable[bytes]], voiced: Callable[[], list[str]],
                 fallback_hero: str | None = None, speaker=None,
                 pause: Callable[[str], float] = lambda hero: 0.3,
                 prepare: Callable[[list[str], Callable[[], bool]], None] | None = None,
                 stale_seconds: float = _STALE_SECONDS,
                 choose: Callable[[list[str]], str] = random.choice):
        self._speak, self._voiced, self._pause, self._prepare = speak, voiced, pause, prepare
        self._speaker = speaker if speaker is not None else Speaker()
        self.fallback_hero = fallback_hero
        self._stale = stale_seconds
        self._choose = choose
        self._codenames = hero_codenames()
        self._seen: set[tuple[str, int]] = set()
        self._said: dict[tuple[str, str], float] = {}
        self._heard_from_game = False
        self.recent: collections.deque[dict] = collections.deque(maxlen=50)

        self._waiting: collections.deque[Line] = collections.deque()
        self._wake = threading.Condition()
        # One message playing and one being made ready behind it; the rest
        # wait in `_waiting`, where a newer one can still take their place.
        self._slots = threading.Semaphore(2)
        self._speeches: queue.Queue[_Speech] = queue.Queue()
        self.match: list[str] = []  # codenames of the heroes last reported in the match
        self._match_changed = threading.Condition()
        for work in (self._make, self._talk, self._ready_voices):
            threading.Thread(target=work, daemon=True).start()

    def receive(self, session: str, number: int, kind: str, sender: str, hero_name: str,
                text: str, channel: str = "", side: str = "") -> str:
        """Take one reported chat row. Returns what was decided, in a few words."""
        if not self._heard_from_game:
            # The game is running: have the player started before the first message.
            self._heard_from_game = True
            threading.Thread(target=self._start_speaker, daemon=True).start()
        record = {"at": time.strftime("%H:%M:%S"), "sender": sender, "hero": hero_name,
                  "channel": channel, "side": side, "kind": kind, "text": text}
        record["decision"] = self._decide(session, number, kind, sender, hero_name, text, record)
        self.recent.append(record)
        print(f"[game] {sender or '?'} ({hero_name or 'hero unknown'}) [{channel}] {text!r}: {record['decision']}"
              if kind != "roster" else f"[game] {record['decision']}", flush=True)
        return record["decision"]

    def _start_speaker(self) -> None:
        try:
            self._speaker.start()
        except Exception as error:
            print(f"[game] no sound: {error}", flush=True)

    def _decide(self, session: str, number: int, kind: str, sender: str, hero_name: str, text: str,
                record: dict) -> str:
        if (session, number) in self._seen:
            return "ignored: reported twice"
        self._seen.add((session, number))
        if kind == "roster":
            return self._match_is(text.split("|"))
        if kind == "ping":
            return "left alone: a ping-menu line, which the game voices itself"
        if kind != "text":
            return "left alone: not a player's message"
        if not text.strip():
            return "ignored: empty"
        if not has_words(text):
            return "left alone: no words in it"  # "?", ":)"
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
        # A hero who is two people (Sinclair) speaks each message whole in one
        # of the two voices, whichever comes up.
        voiced = self._voiced()
        able = [voice for voice in speakers(hero) if voice in voiced]
        if not able:
            return f"not spoken: no voice for {hero_name or HEROES.get(hero, {}).get('name', hero)}"
        hero = able[0] if len(able) == 1 else self._choose(able)
        with self._wake:
            dropped = ""
            if len(self._waiting) >= _QUEUE:
                self._waiting.popleft()
                dropped = " (an older message gave way)"
            self._waiting.append(Line(sender, hero, text, record))
            self._wake.notify()
        return f"queued for {HEROES[hero]['name']}{dropped}"

    def _match_is(self, shown: list[str]) -> str:
        """Note which heroes the game shows in the match (names as its top bar writes them)."""
        voiced = self._voiced()
        known = [self._codenames.get(_key(name)) for name in shown if name.strip()]
        able = [[voice for voice in speakers(hero) if voice in voiced] for hero in known]
        heroes = list(dict.fromkeys(voice for voices in able for voice in voices))
        with self._match_changed:
            if heroes != self.match:  # the same roster reported again must not stop the voices being made ready
                self.match = heroes
                self._match_changed.notify()
        without = sum(not voices for voices in able)
        return (f"in the match: {', '.join(HEROES[h]['name'] for h in heroes) or 'nobody with a voice'}"
                + (f" (and {without} without a voice)" if without else ""))

    def _ready_voices(self) -> None:
        done: list[str] | None = None
        while True:
            with self._match_changed:
                while self.match == done or not self.match:
                    self._match_changed.wait()
                heroes = self.match
            if self._prepare is not None:
                try:
                    self._prepare(heroes, lambda: self.match is heroes)
                except Exception as error:  # a voice not made ready is only a slower first message
                    print(f"[game] could not make voices ready: {error}", flush=True)
            done = heroes

    def _make(self) -> None:
        """Turn waiting messages into sound, one at a time, at most one ahead of what is playing."""
        while True:
            self._slots.acquire()
            with self._wake:
                while not self._waiting:
                    self._wake.wait()
                line = self._waiting.popleft()
            speech = _Speech(line)
            if time.monotonic() - line.received > self._stale:
                self._drop(speech)
                self._slots.release()
                continue
            self._speeches.put(speech)
            started = time.monotonic()
            try:
                for wav in self._speak(line.hero, line.text):
                    speech.pieces.put(wav)
                    if speech.unwanted:
                        break
                line.record["made_in"] = round(time.monotonic() - started, 2)
            except Exception as error:  # one bad message must not end the listening
                print(f"[game] could not speak {line.text!r}: {error}", flush=True)
            speech.pieces.put(None)

    def _talk(self) -> None:
        """Play each message's pieces as they arrive."""
        while True:
            speech = self._speeches.get()
            line, first = speech.line, True
            try:
                while (wav := speech.pieces.get()) is not None:
                    if speech.unwanted:
                        continue
                    if first and time.monotonic() - line.received > self._stale:
                        self._drop(speech)
                        continue
                    starts = self._speaker.play(wav, _BETWEEN_MESSAGES if first else self._pause(line.hero))
                    if first:
                        line.record["heard_after"] = round(starts - line.received, 2)
                    first = False
            except Exception as error:
                print(f"[game] could not play {line.text!r}: {error}", flush=True)
                speech.unwanted = True
            finally:
                self._slots.release()
            if "heard_after" in line.record:
                print(f"[game] {HEROES[line.hero]['name']} said {line.text!r} "
                      f"(heard {line.record['heard_after']:.2f} s after it arrived"
                      + (f", all of it made in {line.record['made_in']:.2f} s)" if "made_in" in line.record else ")"),
                      flush=True)

    def _drop(self, speech: _Speech) -> None:
        speech.unwanted = True
        speech.line.record["decision"] = "dropped: waited too long"
        print(f"[game] dropped, waited too long: {speech.line.text!r}", flush=True)

    def idle(self) -> bool:
        """True when nothing is waiting (the last message may still be playing)."""
        with self._wake:
            return not self._waiting

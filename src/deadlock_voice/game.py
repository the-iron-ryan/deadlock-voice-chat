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
import queue
import random
import re
import shutil
import subprocess
import threading
import time
import wave
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any, NotRequired, Protocol, TypedDict

from . import config
from .audio import read_wav
from .files import read_json
from .heroes import HEROES, speakers
from .paths import DATA_DIR
from .text import has_words
from .voice import convert_wav

QUEUE_SETTINGS: dict[str, Any] = config.load("voice")["chat_queue"]
PLAYBACK_SETTINGS: dict[str, Any] = config.load("voice")["playback"]

STALE_SECONDS: float = QUEUE_SETTINGS["stale_seconds"]
MAX_WAITING: int = QUEUE_SETTINGS["max_waiting"]
REPEAT_SECONDS: float = QUEUE_SETTINGS["repeat_seconds"]
RECENT_ROWS: int = QUEUE_SETTINGS["recent_rows"]

PLAY_RATE: int = PLAYBACK_SETTINGS["play_rate_hz"]
BETWEEN_MESSAGES_SECONDS: float = PLAYBACK_SETTINGS["between_messages_seconds"]
SENTENCE_PAUSE_SECONDS: float = PLAYBACK_SETTINGS["sentence_pause_seconds"]

# ffplay takes raw sound 1,024 samples at a time and keeps a part-filled
# packet to itself until the rest arrives, so everything handed to it is
# padded with silence to whole packets.
PACKET_BYTES: int = 2048


class Row(TypedDict):
    """One reported chat row and what was done with it, as `GameChat.recent` keeps it."""

    at: str  # the time of day it arrived, HH:MM:SS
    sender: str
    hero: str  # as the game's top bar names it
    channel: str
    side: str  # self, ally or enemy
    kind: str  # text, ping, system or roster
    text: str
    decision: NotRequired[str]
    made_in: NotRequired[float]  # seconds the whole of its speech took to make
    heard_after: NotRequired[float]  # seconds from its arrival to its first sound


class Player(Protocol):
    """What `GameChat` needs of a loudspeaker (see `Speaker`)."""

    def start(self) -> None:
        """Have the player running."""

    def play(self, wav: bytes, gap: float = 0.0) -> float:
        """Play `wav` no sooner than `gap` seconds after the last sound, and return when it starts."""


def log(message: str) -> None:
    """Print one line about the game's chat, at once, for the server's log."""
    print(f"[game] {message}", flush=True)


def name_key(name: str) -> str:
    """A hero's name reduced to its lower-case letters and digits, which is how names are matched."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def hero_codenames() -> dict[str, str]:
    """Map every known hero's name, as the game shows it and reduced by `name_key`, to its codename."""
    names = {codename: info.get("game_name", info["name"]) for codename, info in HEROES.items()}
    terms = read_json(DATA_DIR / "game_terms.json")  # not there until `dlv-extract` has run
    if terms is not None:
        names = {**terms["heroes"], **names}
    table: dict[str, str] = {}
    for codename, name in names.items():
        table[name_key(name)] = table[name_key(codename)] = codename
        if name.lower().startswith("the "):
            table[name_key(name[4:])] = codename
    return table


def voices_among(hero: str | None, voiced: list[str]) -> list[str]:
    """List a hero's voices that are among `voiced`: there can be two, for a hero who is two people."""
    return [voice for voice in speakers(hero) if voice in voiced]


def samples_of(wav: bytes, rate: int = PLAY_RATE) -> bytes:
    """Give the sound in `wav` as bare 16-bit mono samples at `rate`, converting it if it is anything else."""
    try:
        sound = read_wav(wav)
    except wave.Error:  # a kind of wav the wave module cannot read; ffmpeg can
        sound = None
    if sound is None or (sound.rate, sound.channels, sound.width) != (rate, 1, 2):
        sound = read_wav(convert_wav(wav, rate))
    return sound.samples.tobytes()


def at_volume(samples: bytes, volume: int) -> bytes:
    """Make 16-bit `samples` quieter: `volume` runs from 0 (silent) to 100 (as they are)."""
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

    def __init__(self, volume: int = 100, rate: int = PLAY_RATE) -> None:
        self.volume, self.rate = volume, rate
        self.process: subprocess.Popen[bytes] | None = None
        self.starting = threading.Lock()
        self.playing = threading.Lock()  # chat and the volume sample come from different threads
        self.ends = 0.0     # when, on the monotonic clock, all that was handed over will have been played
        self.padding = 0.0  # seconds of silence that what was handed over ends with

    def start(self) -> None:
        """Have the player running, which does nothing when it already is.

        Raises
        ------
        RuntimeError
            When ffplay is not installed.
        """
        with self.starting:
            if self.process is not None and self.process.poll() is None:
                return
            if not shutil.which("ffplay"):
                raise RuntimeError("ffplay (part of ffmpeg) is needed to play sound")
            self.process = subprocess.Popen(
                ["ffplay", "-nodisp", "-autoexit", "-loglevel", "error", "-f", "s16le", "-ar", str(self.rate),
                 # Raw sound needs no looking at before it is played.
                 "-probesize", "32", "-analyzeduration", "0", "-fflags", "nobuffer", "-i", "-"],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            self.ends = self.padding = 0.0

    def play(self, wav: bytes, gap: float = 0.0) -> float:
        """Play `wav` after what is playing, and no sooner than `gap` seconds after that ends.

        The call comes back once the sound is handed over, which waits
        while more than a couple of seconds are still to be played.

        Returns
        -------
        float
            When the sound starts, on the monotonic clock.
        """
        samples = at_volume(samples_of(wav, self.rate), self.volume)
        with self.playing:
            self.start()
            now = time.monotonic()
            silent = self.padding + max(0.0, now - self.ends)
            lead = bytes(2 * int(max(0.0, gap - silent) * self.rate))
            tail = bytes(-(len(lead) + len(samples)) % PACKET_BYTES)
            starts = max(now, self.ends) + len(lead) / 2 / self.rate
            self.write(lead + samples + tail)
            self.padding = len(tail) / 2 / self.rate
            self.ends = starts + len(samples) / 2 / self.rate + self.padding
            return starts

    def write(self, sound: bytes) -> None:
        """Hand raw samples to the player, starting another one once if it has gone."""
        for _ in range(2):
            self.start()
            try:
                self.process.stdin.write(sound)
                self.process.stdin.flush()
                return
            except OSError:  # the player has gone (its output was taken away, say): start another
                self.process.kill()
                self.process.wait()
        raise RuntimeError("the sound player keeps stopping")

    def wait(self) -> None:
        """Return when everything handed over has been played."""
        time.sleep(max(0.0, self.ends - time.monotonic()))

    def close(self) -> None:
        """Stop the player, cutting off whatever is still playing."""
        if self.process is not None and self.process.poll() is None:
            self.process.kill()


@dataclass
class Line:
    """A player's message that is to be spoken."""

    sender: str
    hero: str  # codename
    text: str
    record: Row  # its entry in GameChat.recent
    received: float = field(default_factory=time.monotonic)


@dataclass
class Speech:
    """A message on its way out: its sound arrives piece by piece, and None marks the end."""

    line: Line
    pieces: queue.Queue[bytes | None] = field(default_factory=queue.Queue)
    unwanted: bool = False  # set when it went stale before it could start: stop making it


class GameChat:
    """Takes the add-on's reports and speaks the ones that should be spoken.

    Three threads are started with it and run for as long as the program
    does: `make_speeches`, `play_speeches` and `ready_voices`. Only `receive`
    is meant to be called from outside.

    Parameters
    ----------
    speak : Callable[[str, str], Iterable[bytes]]
        Called with a codename and a text, it yields the speech as wavs, to
        be played one after another.
    voiced : Callable[[], list[str]]
        Lists the codenames that can speak now.
    fallback_hero : str, optional
        The codename that speaks for a player whose hero is not known;
        without one, such messages are not spoken.
    speaker : Player, optional
        What plays the sound; a `Speaker` of its own by default.
    pause : Callable[[str], float]
        The seconds of silence between the sentences of a hero's message.
    prepare : Callable[[list[str], Callable[[], bool]], None], optional
        Told who is in the match whenever that changes, to make their voices
        ready; it should stop when its second argument starts returning false.
    stale_seconds : float
        How long a message may wait before it is dropped.
    choose : Callable[[list[str]], str]
        Picks the voice for one message of a hero who has several (see
        `heroes.speakers`).
    """

    def __init__(self, speak: Callable[[str, str], Iterable[bytes]], voiced: Callable[[], list[str]],
                 fallback_hero: str | None = None, speaker: Player | None = None,
                 pause: Callable[[str], float] = lambda hero: SENTENCE_PAUSE_SECONDS,
                 prepare: Callable[[list[str], Callable[[], bool]], None] | None = None,
                 stale_seconds: float = STALE_SECONDS,
                 choose: Callable[[list[str]], str] = random.choice) -> None:
        self.speak, self.voiced, self.pause, self.prepare = speak, voiced, pause, prepare
        self.speaker: Player = speaker if speaker is not None else Speaker()
        self.fallback_hero = fallback_hero
        self.stale_seconds = stale_seconds
        self.choose = choose
        self.codenames = hero_codenames()
        self.seen: set[tuple[str, int]] = set()
        self.said: dict[tuple[str, str], float] = {}
        self.heard_from_game = False
        self.recent: collections.deque[Row] = collections.deque(maxlen=RECENT_ROWS)

        self.waiting: collections.deque[Line] = collections.deque()
        self.wake = threading.Condition()
        # One message playing and one being made ready behind it; the rest
        # wait in `waiting`, where a newer one can still take their place.
        self.slots = threading.Semaphore(2)
        self.speeches: queue.Queue[Speech] = queue.Queue()
        self.match: list[str] = []  # codenames of the heroes last reported in the match
        self.match_changed = threading.Condition()
        for work in (self.make_speeches, self.play_speeches, self.ready_voices):
            threading.Thread(target=work, daemon=True).start()

    def receive(self, session: str, number: int, kind: str, sender: str, hero_name: str,
                text: str, channel: str = "", side: str = "") -> str:
        """Take one reported chat row, and return what was decided about it, in a few words."""
        if not self.heard_from_game:
            # The game is running: have the player started before the first message.
            self.heard_from_game = True
            threading.Thread(target=self.start_speaker, daemon=True).start()
        record: Row = {"at": time.strftime("%H:%M:%S"), "sender": sender, "hero": hero_name,
                  "channel": channel, "side": side, "kind": kind, "text": text}
        record["decision"] = self.decide(session, number, kind, sender, hero_name, text, record)
        self.recent.append(record)
        log(f"{sender or '?'} ({hero_name or 'hero unknown'}) [{channel}] {text!r}: {record['decision']}"
            if kind != "roster" else record["decision"])
        return record["decision"]

    def start_speaker(self) -> None:
        """Start the sound player, and say so in the log when that fails."""
        try:
            self.speaker.start()
        except Exception as error:
            log(f"no sound: {error}")

    def decide(self, session: str, number: int, kind: str, sender: str, hero_name: str, text: str,
               record: Row) -> str:
        """Sort one reported row, queue it if it is to be spoken, and return the decision in a few words."""
        if (session, number) in self.seen:
            return "ignored: reported twice"
        self.seen.add((session, number))
        if kind == "roster":
            return self.set_match(text.split("|"))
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
        if now - self.said.get(said, -1e9) < REPEAT_SECONDS:
            return "ignored: reported twice"
        self.said = {k: t for k, t in self.said.items() if now - t < REPEAT_SECONDS}
        self.said[said] = now

        hero = self.codenames.get(name_key(hero_name)) if hero_name else None
        if hero is None:
            if not self.fallback_hero:
                return "not spoken: hero unknown" + (f" ({hero_name!r})" if hero_name else "")
            hero = self.fallback_hero
        # A hero who is two people (Sinclair) speaks each message whole in one
        # of the two voices, whichever comes up.
        able = voices_among(hero, self.voiced())
        if not able:
            return f"not spoken: no voice for {hero_name or HEROES.get(hero, {}).get('name', hero)}"
        hero = able[0] if len(able) == 1 else self.choose(able)
        with self.wake:
            dropped = ""
            if len(self.waiting) >= MAX_WAITING:
                self.waiting.popleft()
                dropped = " (an older message gave way)"
            self.waiting.append(Line(sender, hero, text, record))
            self.wake.notify()
        return f"queued for {HEROES[hero]['name']}{dropped}"

    def set_match(self, shown: list[str]) -> str:
        """Note which heroes the game shows in the match, by the names its top bar writes, and say who they are."""
        voiced = self.voiced()
        known = [self.codenames.get(name_key(name)) for name in shown if name.strip()]
        able = [voices_among(hero, voiced) for hero in known]
        heroes = list(dict.fromkeys(voice for voices in able for voice in voices))
        with self.match_changed:
            if heroes != self.match:  # the same roster reported again must not stop the voices being made ready
                self.match = heroes
                self.match_changed.notify()
        without = sum(not voices for voices in able)
        return (f"in the match: {', '.join(HEROES[h]['name'] for h in heroes) or 'nobody with a voice'}"
                + (f" (and {without} without a voice)" if without else ""))

    def ready_voices(self) -> None:
        """Have `prepare` make the voices ready each time the heroes in the match change; runs for ever."""
        done: list[str] | None = None
        while True:
            with self.match_changed:
                while self.match == done or not self.match:
                    self.match_changed.wait()
                heroes = self.match
            if self.prepare is not None:
                try:
                    self.prepare(heroes, lambda: self.match is heroes)
                except Exception as error:  # a voice not made ready is only a slower first message
                    log(f"could not make voices ready: {error}")
            # A roster that changed while they were being made ready is not done,
            # even if it has since changed back to the same heroes.
            done = heroes if self.match is heroes else None

    def is_stale(self, line: Line) -> bool:
        """Whether a message has waited too long to be worth speaking."""
        return time.monotonic() - line.received > self.stale_seconds

    def make_speeches(self) -> None:
        """Turn waiting messages into sound, one at a time and at most one ahead of what is playing; runs for ever."""
        while True:
            self.slots.acquire()
            with self.wake:
                while not self.waiting:
                    self.wake.wait()
                line = self.waiting.popleft()
            speech = Speech(line)
            if self.is_stale(line):
                self.drop_stale(speech)
                self.slots.release()
                continue
            self.speeches.put(speech)
            started = time.monotonic()
            try:
                for wav in self.speak(line.hero, line.text):
                    speech.pieces.put(wav)
                    if speech.unwanted:
                        break
                line.record["made_in"] = round(time.monotonic() - started, 2)
            except Exception as error:  # one bad message must not end the listening
                log(f"could not speak {line.text!r}: {error}")
            speech.pieces.put(None)

    def play_speeches(self) -> None:
        """Play each message's pieces as they arrive; runs for ever."""
        while True:
            speech = self.speeches.get()
            line, first = speech.line, True
            try:
                while (wav := speech.pieces.get()) is not None:
                    if speech.unwanted:
                        continue
                    if first and self.is_stale(line):
                        self.drop_stale(speech)
                        continue
                    starts = self.speaker.play(wav, BETWEEN_MESSAGES_SECONDS if first else self.pause(line.hero))
                    if first:
                        line.record["heard_after"] = round(starts - line.received, 2)
                    first = False
            except Exception as error:
                log(f"could not play {line.text!r}: {error}")
                speech.unwanted = True
            finally:
                self.slots.release()
            if "heard_after" in line.record:
                log(f"{HEROES[line.hero]['name']} said {line.text!r} "
                    f"(heard {line.record['heard_after']:.2f} s after it arrived"
                    + (f", all of it made in {line.record['made_in']:.2f} s)" if "made_in" in line.record else ")"))

    def drop_stale(self, speech: Speech) -> None:
        """Give up on a message that waited too long, and stop its speech being made."""
        speech.unwanted = True
        speech.line.record["decision"] = "dropped: waited too long"
        log(f"dropped, waited too long: {speech.line.text!r}")

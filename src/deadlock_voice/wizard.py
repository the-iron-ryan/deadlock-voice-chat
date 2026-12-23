"""What the installer's two front ends share: the terminal wizard (tui.py) and the window (gui.py).

Nothing here draws anything. It finds out what is on this machine (`Facts`),
turns that into the rows and menu lines both front ends show, holds what was
chosen (`Choices`), and runs the installation: the plain installer
(install.py) as a child process whose output is followed step by step
(`Runner`). The steps themselves are install.py's alone.
"""

from __future__ import annotations

import codecs
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

import psutil

from . import add_hero, addon, autostart, engine, gpu, weights
from .gsv import GsvServer
from .heroes import HEROES
from .install import (REPORT, STEPS, TRAIN_CARD, TRAIN_HINT, TRAIN_MINUTES, VOICE_TIERS, recommended_voices, saved_choices,
                      start_training, training_time, voices_memory)  # noqa: F401  (the front ends start it from here)
from .paths import DATA_DIR, PROJECT_ROOT, find_game_dir
from .system import WINDOWS, background, stop_tree

TITLE = "Deadlock Voice Chat"
LOG = DATA_DIR / "logs" / "install.log"

# On disk, beside the download itself: the speech engine with PyTorch and its
# base models, and a hero's lines once they are out of the game's files.
ENGINE_BYTES = int(10e9)
LINES_BYTES = int(0.27e9)
# The engine's part for one more AMD chip (0.62 GB, measured for the RX 7900's).
ENGINE_PART_BYTES = int(0.65e9)
# A voice trained here, with what training leaves beside it (measured over 45): the two weights
# (0.33 GB), the clips as the trainers want them (0.8 GB) and the weights of the epochs on the way
# (0.8 GB). While one trains, its checkpoints take up to 2.8 GB more, and are deleted after.
TRAINED_BYTES = int(2.0e9)
TRAINING_SPARE_BYTES = int(2.8e9)
NO_CARD = ("No supported graphics card was found. The mod needs an NVIDIA card (GTX 16, RTX 20 or newer) or an "
           "AMD Radeon card, with its maker's own driver installed; a laptop's own graphics card will do. "
           "Install or update the driver, and run this again.")
# What the README asks for.
LEAST_CARD, LEAST_RAM = 8 * 2**30, 16 * 2**30

SLIDER = "Settings > Audio > Volume > Chat Voices (Mod)"


def gb(size: float) -> str:
    """A size as people read it: "14.8 GB", "330 MB"."""
    return f"{size / 1e9:.1f} GB" if size >= 0.95e9 else f"{size / 1e6:.0f} MB"


def _memory(size: float) -> str:
    """A graphics card's memory, which is sold in powers of two: one that reports 23.98 GiB is a 24 GB card."""
    return f"{size / 2**30:.0f} GB" if size >= 2**30 else f"{size / 2**20:.0f} MB"


def _ram(size: float) -> str:
    """A PC's memory as it is sold: the system keeps a little of 32 GB for itself and reports 30.6."""
    return f"{-(-size // 2**31) * 2:.0f} GB"


@dataclass
class Facts:
    """What was found on this machine before anything is asked."""

    system: str = ""
    card: gpu.Card | None = None
    ram: int = 0
    free: int = 0  # bytes left on the disk this copy of the mod is on
    game_dir: Path | None = None
    game_running: bool = False
    training: bool = False  # a voice is being trained or measured here right now
    engine_installed: bool = False
    engine_part: str = ""  # the card's chip, if the engine is there but was installed for another card
    addon_installed: bool = False
    can_autostart: bool = True
    states: dict[str, str] = field(default_factory=dict)  # weights.state of every hero
    sizes: dict[str, int] = field(default_factory=dict)  # bytes to download for each
    saved: dict = field(default_factory=dict)  # the watcher's options from last time
    saved_heroes: list[str] | None = None
    saved_addon: bool = True  # False: the add-on was left out last time
    saved_train: bool = False  # True: the voices were to be trained here, not downloaded
    saved_autostart: bool = True
    volume: int = 100
    problems: list[str] = field(default_factory=list)  # each one stops the installation
    notes: list[str] = field(default_factory=list)  # worth knowing, and no more

    @classmethod
    def gather(cls, asked_gpu: str | None = None) -> "Facts":
        facts = cls(system=_system(), ram=psutil.virtual_memory().total,
                    free=shutil.disk_usage(PROJECT_ROOT).free)
        facts.card = gpu.largest(gpu.nvidia_cards() + gpu.amd_cards())
        try:
            facts.game_dir = find_game_dir()
        except FileNotFoundError:
            facts.problems.append("Deadlock was not found. Install it through Steam, start it once, "
                                  "and run this again.")
        if not WINDOWS and (missing := [name for name in ("ffmpeg", "ffplay") if not shutil.which(name)]):
            facts.problems.append(f"{' and '.join(missing)} missing. Install ffmpeg with your package manager "
                                  "(apt install ffmpeg, dnf install ffmpeg, pacman -S ffmpeg) and run this again.")
        facts.engine_installed = engine.is_installed()
        facts.engine_part = gpu.missing_chip()
        if not facts.engine_installed or asked_gpu:
            try:
                engine.choose_gpu(asked_gpu)
            except SystemExit as stopped:
                facts.problems.append(NO_CARD if str(stopped).startswith("No supported graphics card")
                                      else str(stopped))
        facts.game_running = addon.game_is_running()
        facts.training = bool(add_hero.runs()) or autostart.training_is_running()
        facts.addon_installed = addon.is_installed()
        facts.can_autostart = WINDOWS or autostart._has_systemd()
        facts.states = {hero: weights.state(hero) for hero in HEROES}
        facts.sizes = weights.sizes(list(HEROES))
        facts.saved = autostart._saved()
        before = saved_choices()
        facts.saved_heroes, facts.saved_addon, facts.saved_autostart, facts.saved_train = (
            before["heroes"], before["addon"], before["autostart"], before["train"])
        facts.volume = addon.volume()
        facts.notes = _notes(facts)
        return facts

    @property
    def first_time(self) -> bool:
        return not (self.engine_installed or self.addon_installed or self.voiced)

    @property
    def voiced(self) -> list[str]:
        return [hero for hero, state in self.states.items() if state != "missing"]


def _system() -> str:
    if WINDOWS:
        return f"Windows {11 if sys.getwindowsversion().build >= 22000 else platform.release()}"
    try:
        return platform.freedesktop_os_release().get("PRETTY_NAME") or "Linux"
    except OSError:
        return platform.system()


def _notes(facts: Facts) -> list[str]:
    notes = []
    if facts.engine_part and facts.card:
        notes.append(f"The speech engine was installed with another graphics card. The part for this one "
                     f"({facts.card.name}) is added now, about {gb(ENGINE_PART_BYTES)}; the other stays, "
                     "so the voices work with either card.")
    if facts.training:
        notes.append(f"A voice is being trained on this PC right now; how far it is, is in {add_hero.STATUS}. "
                     "Installing does not disturb it, and no second training is started beside it.")
    if facts.game_running:
        notes.append("Deadlock is running, and it reads the add-on only when it starts. Close the game first "
                     "if this is the first install, or if the game has been updated since the last one.")
    if facts.card and facts.card.total < LEAST_CARD - 2**29:
        notes.append(f"This graphics card has {_memory(facts.card.total)} of memory. The voices share it with "
                     "the game and are made for 8 GB and more, so the game may run short.")
    if facts.ram < LEAST_RAM - 2**30:
        notes.append(f"This PC has {_ram(facts.ram)} of memory (RAM); 16 GB is what the mod is made for.")
    if not facts.can_autostart:
        notes.append("Starting with the game needs systemd's user services, which this system lacks: "
                     "start `uv run dlv-chat` yourself before the game.")
    return notes


def found(facts: Facts) -> list[tuple[str, str]]:
    """The welcome page's table: what was found, as (what, value) rows."""
    card = facts.card
    voices = len(facts.voiced)
    return [
        ("System", facts.system),
        ("Graphics card", f"{card.name}, {_memory(card.total)}" if card else "none found"),
        ("Memory (RAM)", _ram(facts.ram)),
        ("Free disk space", gb(facts.free)),
        ("Deadlock", str(facts.game_dir.parents[1]) if facts.game_dir else "not found"),
        ("Installed so far", "nothing: this is a first install" if facts.first_time else ", ".join(filter(None, [
            "the speech engine" if facts.engine_installed
            else "the speech engine, for another graphics card" if facts.engine_part else "",
            f"{voices} of {len(HEROES)} voices" if voices else "",
            "the add-on in the game" if facts.addon_installed else ""]))),
    ]


@dataclass(frozen=True)
class HeroRow:
    """One line of the voices checklist: a hero, with every voice the hero has."""

    heroes: tuple[str, ...]  # codenames; the first one names the row
    name: str
    state: str  # "missing", "current", "behind" or "own": the least finished of its voices
    size: int  # bytes that ticking it downloads
    note: str

    @property
    def key(self) -> str:
        return self.heroes[0]


_NOTE = {"current": "installed", "own": "trained here", "behind": "update, {size}", "missing": "{size}"}
_ORDER = ("missing", "behind", "own", "current")


def hero_rows(facts: Facts) -> list[HeroRow]:
    """The checklist, by name. A hero with two voices (Sinclair) is one row."""
    rows, others = [], {other for hero in HEROES.values() for other in hero.get("other_speakers", ())}
    for hero, entry in HEROES.items():
        if hero in others:
            continue
        group = (hero, *entry.get("other_speakers", ()))
        state = min((facts.states.get(each, "missing") for each in group), key=_ORDER.index)
        size = sum(facts.sizes.get(each, weights.VOICE_DOWNLOAD) for each in group
                   if facts.states.get(each, "missing") in ("missing", "behind"))
        name = entry.get("game_name", entry["name"]) + (f" ({len(group)} voices)" if len(group) > 1 else "")
        rows.append(HeroRow(group, name, state, size, _NOTE[state].format(size=gb(size))))
    return sorted(rows, key=lambda row: row.name.removeprefix("The ").lower())


def ticked_at_first(facts: Facts, rows: list[HeroRow]) -> set[str]:
    """The rows that start ticked: all of them, or the ones chosen last time. What is here stays ticked."""
    if facts.saved_heroes is None:
        return {row.key for row in rows}
    return {row.key for row in rows if row.state != "missing" or set(row.heroes) & set(facts.saved_heroes)}


def heroes_of(rows: list[HeroRow], ticked: set[str]) -> list[str] | None:
    """The codenames behind the ticked rows; None when every row is ticked, which is "all"."""
    if all(row.key in ticked for row in rows):
        return None
    return [hero for row in rows if row.key in ticked for hero in row.heroes]


def to_download(rows: list[HeroRow], ticked: set[str], train: bool = False) -> int:
    """Bytes of voices that the ticked rows download; none where the voices are trained here."""
    return 0 if train else sum(row.size for row in rows if row.key in ticked)


# ------------------------------------------------- downloading the voices, or training them

SOURCES = (("download", "Download the published voices", "recommended"),
           ("train", "Train them yourself on this PC", "takes hours and a large graphics card"))
VOICES_LEAD = ("Tick the heroes whose voices you want. A hero without a voice is not spoken in the game; "
               "you can add more later by running this again.")


def to_train(facts: Facts, rows: list[HeroRow], ticked: set[str]) -> list[str]:
    """The voices that the ticked rows leave to train: those that are not here. A voice that is here,
    downloaded or trained, is left as it is."""
    return [hero for row in rows if row.key in ticked for hero in row.heroes
            if facts.states.get(hero, "missing") == "missing"]


def row_note(row: HeroRow, train: bool = False) -> str:
    """What the checklist says beside a hero; where the voices are trained here, nothing is downloaded."""
    if not train:
        return row.note
    return {"missing": "to train", "behind": "installed"}.get(row.state, row.note)


def train_warning(facts: Facts, voices: int) -> str:
    """What someone has to know before choosing to train: how long, and on what."""
    time = (f"about {TRAIN_MINUTES} minutes for each voice, {training_time(voices)} for the {voices} ticked here"
            if voices > 1 else f"about {TRAIN_MINUTES} minutes for a voice")
    text = (f"Training takes a long time: {time}, with the PC left on and Deadlock closed. It needs a large "
            f"graphics card, {_memory(TRAIN_CARD)} of video memory or more. Nothing is downloaded, and voices "
            "that are here already are left as they are.")
    if facts.card and facts.card.total < TRAIN_CARD - 2**29:
        text += (f" This card has {_memory(facts.card.total)}: training is likely to stop for lack of "
                 "video memory.")
    elif not facts.card:
        text += " No graphics card was found here."
    return text


def training_offer(voices: int) -> str:
    """The last page, where the voices were left to train: what is still to do, and that it starts here."""
    return (f"{voices} voice{'s are' if voices != 1 else ' is'} still to be trained on this PC, "
            f"{training_time(voices)}. Until then {'those heroes are' if voices != 1 else 'that hero is'} not "
            "spoken in the game. Start the training here, or later by running the installer again.")


START_TRAINING = "Start training"


def voices_totals(facts: Facts, rows: list[HeroRow], ticked: set[str], train: bool = False) -> tuple[str, str]:
    """Under the checklist: what is ticked and what it comes to, and a word on what was unticked."""
    size = to_download(rows, ticked, train)
    if train:
        voices = len(to_train(facts, rows, ticked))
        does = f"{voices} to train, {training_time(voices)}" if voices else "nothing to train"
    else:
        does = f"{gb(size)} to download" if size else "nothing to download"
    kept = sum(1 for row in rows if row.key not in ticked and row.state != "missing")
    return (f"{len(ticked)} of {len(rows)} ticked   {does}   {gb(facts.free)} free",
            f"{kept} unticked {'are' if kept != 1 else 'is'} installed and stay{'' if kept != 1 else 's'}: "
            "nothing is deleted" if kept else "")


@dataclass(frozen=True)
class MenuLine:
    """One choice of how many voices to keep on the graphics card."""

    voices: int
    label: str
    cards: str  # which cards it is for
    memory: str  # the video memory it takes
    recommended: bool = False

    @property
    def detail(self) -> str:
        return f"{self.cards}, takes {self.memory} of video memory" if self.cards else f"takes {self.memory} of video memory"


_FOR = {1: "for cards under 12 GB", 6: "for 12 and 16 GB cards", 12: "for 20 GB and more"}
_NAMED = {1: "1 voice", 6: "6 voices (one team)", 12: "12 voices (a full match)"}
RECOMMENDED = "recommended for your card"


def _takes(voices: int) -> str:
    return f"about {voices_memory(voices) / 2**30:.1f} GB"


def voices_menu(facts: Facts) -> tuple[list[MenuLine], int]:
    """The menu's lines, and how many voices it starts on: as last time, else what suits the card."""
    suits = recommended_voices(facts.card.total) if facts.card else None
    lines = [MenuLine(voices, _NAMED[voices], _FOR[voices], _takes(voices), voices == suits)
             for _, voices in VOICE_TIERS]
    before = facts.saved.get("voices") or None  # 0: what suits the card, whichever is in use
    if before is not None and before not in [line.voices for line in lines]:
        lines.append(MenuLine(before, f"Your setting: {before} voice{'s' if before != 1 else ''}", "", _takes(before)))
    return lines, before if before is not None else suits if suits is not None else 12


VOLUME_HELP = f"You can also change it in the game at any time, under {SLIDER}."
VOICES_HELP = ("Every hero still speaks whichever you pick. A hero whose voice is not loaded "
               "takes a second or two longer the first time, and more voices kept loaded "
               "leave less video memory for the game. The recommended choice follows the "
               "graphics card: with another card connected later, that card's number is used.")


@dataclass
class Choices:
    """What the wizard's pages come to."""

    heroes: list[str] | None = None  # None: all of them
    voices: int = 12
    suits: int | None = None  # what suits this card; chosen, the number follows whichever card is in use later
    game_hero: str | None = None  # None: a player whose hero is not known is not spoken
    volume: int | None = None  # None: as it is
    autostart: bool = True
    addon: bool = True
    gpu: str | None = None
    train: bool = False  # True: the voices are trained here, and none is downloaded

    @classmethod
    def at_first(cls, facts: Facts, args=None) -> "Choices":
        """Before anything is touched: as last time, with what the command line asked for on top."""
        chosen = cls(voices=voices_menu(facts)[1], game_hero=facts.saved.get("game_hero"),
                     suits=recommended_voices(facts.card.total) if facts.card else None,
                     autostart=facts.can_autostart and facts.saved_autostart, addon=facts.saved_addon,
                     train=facts.saved_train)
        if args is not None:
            if isinstance(getattr(args, "train", None), bool):  # install.py has settled it from last time
                chosen.train = args.train
            chosen.voices = args.voices or chosen.voices
            if args.game_hero:
                chosen.game_hero = None if args.game_hero == "none" else args.game_hero
            chosen.volume = args.volume
            chosen.autostart = chosen.autostart and not args.no_autostart
            chosen.addon = chosen.addon and not args.no_addon
            chosen.gpu = args.gpu
        return chosen


def command(choices: Choices) -> list[str]:
    """The plain installer, told everything, so that it asks nothing."""
    # The line recommended for the card is passed on as 0, "what suits the card in use": the voice
    # server then asks each time it starts, and a PC with two cards in turn gets each card's number.
    voices = 0 if choices.voices == choices.suits else choices.voices
    made = [sys.executable, "-u", "-m", "deadlock_voice.install", "--yes", "--voices", str(voices),
            "--game-hero", choices.game_hero or "none", "--train" if choices.train else "--download"]
    for hero in choices.heroes if choices.heroes is not None else ["all"]:
        made += ["--hero", hero]
    if choices.volume is not None:
        made += ["--volume", str(choices.volume)]
    if choices.gpu:
        made += ["--gpu", choices.gpu]
    if not choices.autostart:
        made.append("--no-autostart")
    if not choices.addon:
        made.append("--no-addon")
    return made


@dataclass(frozen=True)
class Summary:
    """The review page: what pressing Install does."""

    lines: list[tuple[str, str]]  # (what, how much or how)
    voices: int  # bytes of voices to download
    disk: int  # bytes the disk has to take in all
    short: bool  # the disk is too small for it


def summary(facts: Facts, rows: list[HeroRow], ticked: set[str], choices: Choices) -> Summary:
    fetch = [] if choices.train else [row for row in rows if row.key in ticked and row.size]
    voices = to_download(rows, ticked, choices.train)
    training = to_train(facts, rows, ticked) if choices.train else []
    new_lines = sum(1 for row in rows if row.key in ticked for hero in row.heroes
                    if facts.states.get(hero, "missing") == "missing")
    engine_size = 0 if facts.engine_installed else ENGINE_PART_BYTES if facts.engine_part else ENGINE_BYTES
    disk = engine_size + voices + new_lines * LINES_BYTES
    if training:
        disk += len(training) * TRAINED_BYTES + TRAINING_SPARE_BYTES
    kept = sum(1 for row in rows if row.key not in ticked and row.state != "missing")
    lines = [("Speech engine", "up to date" if facts.engine_installed
              else f"add the part for this graphics card, about {gb(ENGINE_PART_BYTES)}" if facts.engine_part
              else f"download and set up, about {gb(ENGINE_BYTES)} on disk")]
    if choices.train:
        lines.append(("Voices", f"none downloaded: {len(training)} to train on this PC, "
                                f"{training_time(len(training))}; you start it at the end"
                      if training else "none downloaded, and none to train: every ticked hero has a voice"))
        if training:
            small = facts.card is not None and facts.card.total < TRAIN_CARD - 2**29
            lines.append(("Training", f"needs a large graphics card, {_memory(TRAIN_CARD)} of video memory or more"
                          + (f": this one has {_memory(facts.card.total)}, so it is likely to stop for lack of it"
                             if small else "") + "; the PC left on, and Deadlock closed"))
        here = sum(1 for row in rows if row.key in ticked for hero in row.heroes
                   if facts.states.get(hero, "missing") != "missing")
        if here and training:
            lines.append(("", f"{here} ticked voice{'s are' if here != 1 else ' is'} already here and "
                              f"{'are' if here != 1 else 'is'} left as {'they are' if here != 1 else 'it is'}"))
    else:
        lines.append(("Voices", f"download {len(fetch)}, {gb(voices)}" if fetch else "nothing to download"))
    if kept:
        lines.append(("", f"{kept} unticked voice{'s are' if kept != 1 else ' is'} already here and "
                          f"stay{'' if kept != 1 else 's'}: nothing is deleted"))
    lines.append(("Heroes' lines", "taken from your own copy of the game"))
    lines.append(("Voices kept loaded", f"{choices.voices}, about {voices_memory(choices.voices) / 2**30:.1f} GB "
                                        "of video memory"))
    lines.append(("Unknown hero", f"spoken as {HEROES[choices.game_hero]['name']}" if choices.game_hero
                  else "not spoken"))
    if choices.volume is not None:
        lines.append(("Volume", f"{choices.volume}%"))
    lines.append(("Add-on", ("left as it is: Deadlock is running" if facts.game_running
                             else "updated in the game's folder" if facts.addon_installed
                             else "put into the game's folder") if choices.addon
                  else "not installed: the game's chat is not spoken"))
    lines.append(("Starting with the game", "yes" if choices.autostart else "no: start `uv run dlv-chat` yourself"))
    lines.append(("Disk space", f"needs about {gb(disk)}, {gb(facts.free)} free" if disk else "nothing more needed"))
    return Summary(lines, voices, disk, disk > facts.free)


# ---------------------------------------------------------------- running it

@dataclass(frozen=True)
class Step:
    """A step has begun: `index` in STEPS, or len(STEPS) for the closing report."""
    index: int
    title: str


@dataclass(frozen=True)
class Line:
    """A finished line of output."""
    text: str


@dataclass(frozen=True)
class Now:
    """A line still being rewritten in place (a download's progress), or how far along it all is."""
    text: str


@dataclass(frozen=True)
class Done:
    code: int


_PART = re.compile(r"^== (\d+)/(\d+) ")  # the engine's own steps
_COUNTED = re.compile(r"^\[(\d+)/(\d+)\] ")  # heroes' lines
_VOICE = re.compile(r"^  \S.*? (downloaded \(|up to date$|kept: |not in this release$)")  # weights._row


class Progress:
    """Follows the plain installer's output: which step it is on, how far along, what it reported."""

    def __init__(self, voices: int = 0):
        self.step = -1  # before the first step
        self.share = 0.0  # of the step it is on
        self.report: list[str] = []
        self.last: deque[str] = deque(maxlen=40)
        self._voices, self._fetched = max(voices, 1), 0
        self._reported = False  # the report is over: what follows is for someone at a terminal
        self._decode = codecs.getincrementaldecoder("utf-8")("replace")
        self._held = ""

    @property
    def fraction(self) -> float:
        """Of the whole installation, 0 to 1."""
        return min(1.0, max(0.0, (self.step + self.share) / len(STEPS))) if self.step >= 0 else 0.0

    def feed(self, data: bytes) -> list[Step | Line | Now]:
        """What `data`, the next piece of output, amounts to."""
        events: list = []
        self._held += self._decode.decode(data)
        # A line ends with \n, on Windows with \r\n. A \r by itself rewrites the line: a download's
        # progress. One at the very end is kept back, since its \n may come with the next piece.
        *whole, self._held = re.split(r"(?<=\n)|(?<=\r)(?!\n|\Z)", self._held)
        for piece in whole:
            text = piece.rstrip("\r\n")
            if piece.endswith("\r") or not text.strip():
                if text.strip():
                    events.append(Now(text.strip()))
                continue
            events += self._line(text)
        return events

    def close(self) -> list[Step | Line | Now]:
        rest, self._held = self._held, ""
        return self._line(rest) if rest.strip() and not rest.endswith("\r") else []

    def _line(self, text: str) -> list:
        self.last.append(text)
        if text.startswith("== ") and text[3:] in (*STEPS, REPORT):
            self.step = len(STEPS) if text[3:] == REPORT else STEPS.index(text[3:])
            self.share = 0.0
            return [Step(self.step, text[3:])]
        if self.step == len(STEPS):
            self._reported = self._reported or text.startswith(TRAIN_HINT)
            if not self._reported:
                self.report.append(text)
        elif part := _PART.match(text) or _COUNTED.match(text):
            self.share = (int(part[1]) - 1) / max(int(part[2]), 1)
        elif self.step == 1 and _VOICE.match(text):
            self._fetched += 1
            self.share = min(1.0, self._fetched / self._voices)
        return [Line(text)]


class Runner:
    """The installation: the plain installer as a child process, its output as events.

    `events()` is read from a thread of the front end's own; `stop()` may be
    called from any other and ends the child with everything it started.
    """

    def __init__(self, arguments: list[str], voices: int = 0, log: Path = LOG, cwd: Path = PROJECT_ROOT):
        self.arguments, self.log, self.cwd = arguments, log, cwd
        self.progress = Progress(voices)
        self.code: int | None = None
        self.stopped = False
        self._child: subprocess.Popen | None = None
        self._lock = threading.Lock()

    def events(self) -> Iterator[Step | Line | Now | Done]:
        environment = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1",
                       "COLUMNS": "100", "NO_COLOR": "1"}
        self.log.parent.mkdir(parents=True, exist_ok=True)
        with self.log.open("wb") as log:
            with self._lock:  # so that a stop() at this very moment either prevents the start or finds the child
                if not self.stopped:
                    self._child = subprocess.Popen(self.arguments, cwd=self.cwd, env=environment,
                                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                   stderr=subprocess.STDOUT, **background())
            if self._child is None:
                self.code = 1
                yield Done(1)
                return
            while data := self._child.stdout.read1(65536):
                log.write(data)
                log.flush()
                yield from self.progress.feed(data)
            yield from self.progress.close()
            self._child.stdout.close()
            self.code = self._child.wait()
        yield Done(self.code)

    def stop(self) -> None:
        with self._lock:
            self.stopped = True
            child = self._child
        if child is not None and child.poll() is None:
            stop_tree(child, grace=5.0)

    @property
    def failed_step(self) -> str:
        """The step it stopped in, for the page that says what went wrong."""
        step = self.progress.step
        return REPORT if step >= len(STEPS) else STEPS[step] if step >= 0 else "Getting started"

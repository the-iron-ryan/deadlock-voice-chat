"""What the installer's two front ends share: the terminal wizard (tui.py) and the window (gui.py).

Nothing here draws anything. It finds out what is on this machine (`Facts`),
turns that into the rows and menu lines both front ends show, holds what was
chosen (`Choices`), keeps the wizard's state from page to page (`Session`),
and runs the installation: the plain installer (install.py) as a child process
whose output is followed step by step (`Runner`). The steps themselves are
install.py's alone.
"""

from __future__ import annotations

import argparse
import codecs
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, TypedDict

import psutil

from . import add_hero, addon, autostart, config, engine, gpu, weights
from .heroes import HEROES
from .install import (REPORT, STEPS, TRAIN_CARD, TRAIN_HINT, TRAIN_MINUTES, plural, recommended_voices,
                      saved_choices, start_training, training_time, voices_memory)
from .paths import LOGS_DIR, PROJECT_ROOT, find_game_dir
from .system import WINDOWS, background, stop_tree

SETTINGS: dict[str, Any] = config.load("installer")
TEXTS: dict[str, Any] = SETTINGS["texts"]

LOG: Path = LOGS_DIR / "install.log"

# What the review page counts as taken on disk, beside the downloads themselves.
ENGINE_BYTES: int = int(SETTINGS["disk"]["engine_gb"] * 1e9)
ENGINE_PART_BYTES: int = int(SETTINGS["disk"]["engine_part_gb"] * 1e9)
LINES_BYTES: int = int(SETTINGS["disk"]["hero_lines_gb"] * 1e9)
TRAINED_BYTES: int = int(SETTINGS["disk"]["trained_voice_gb"] * 1e9)
TRAINING_SPARE_BYTES: int = int(SETTINGS["disk"]["training_spare_gb"] * 1e9)

LEAST_CARD: int = SETTINGS["minimum"]["card_gib"] * 2**30
LEAST_RAM: int = SETTINGS["minimum"]["ram_gib"] * 2**30
# A card reports a little less memory than the size on its box, and a PC a little less still.
CARD_SLACK_BYTES: int = 2**29
RAM_SLACK_BYTES: int = 2**30

# How many voices are kept loaded where neither a card nor an earlier choice says: a full match.
FULL_MATCH_VOICES: int = 12
TIER_LABELS: dict[int, str] = {tier["voices"]: tier["label"] for tier in SETTINGS["voice_tiers"]}
TIER_CARDS: dict[int, str] = {tier["voices"]: tier["cards"] for tier in SETTINGS["voice_tiers"]}

TITLE: str = TEXTS["title"]
SLIDER: str = TEXTS["slider"]
NO_CARD: str = TEXTS["no_card"]
PROBLEMS_STOP: str = TEXTS["problems_stop"]
SOURCES: tuple[tuple[str, str, str], ...] = tuple(
    (source["key"], source["label"], source["hint"]) for source in TEXTS["sources"])
VOICES_LEAD: str = TEXTS["voices_lead"]
TIERS_LEAD: str = TEXTS["tiers_lead"]
RECOMMENDED: str = TEXTS["recommended"]
VOICES_HELP: str = TEXTS["voices_help"]
VOLUME_HELP: str = TEXTS["volume_help"].format(slider=SLIDER)
ADDON_TICK: str = TEXTS["addon_tick"]
DISK_SHORT: str = TEXTS["disk_short"]
START_TRAINING: str = TEXTS["start_training"]
PLAY_NOW: str = TEXTS["play_now"]
LOUDNESS_HELP: str = TEXTS["loudness_help"].format(slider=SLIDER)
RUN_AGAIN: str = TEXTS["run_again"]
RETRY_HELP: str = TEXTS["retry_help"]
LOG_HELP: str = f"Everything it printed is in {LOG}."
STOPPING: str = "Stopping ..."

VoiceState = Literal["missing", "current", "behind", "own"]
Page = Literal["welcome", "voices", "settings", "review", "progress", "done"]
StepState = Literal["waiting", "running", "done"]
Emphasis = Literal["", "bold", "dim", "warn"]

PAGES: tuple[Page, ...] = ("welcome", "voices", "settings", "review", "progress", "done")
PAGE_NAMES: dict[Page, str] = {"welcome": "Welcome", "voices": "Voices", "settings": "Settings", "review": "Review",
                               "progress": "Installing", "done": "Done"}
# The pages that Back leaves: before them there is nothing to go back to, and after them no way back.
BACK_PAGES: tuple[Page, ...] = ("voices", "settings", "review")
# How a step is marked while the installation runs: its sign, and which of the palette's colours it takes.
STEP_MARKS: dict[StepState, tuple[str, str]] = {"waiting": ("·", "dim"), "running": ("▶", "pale"),
                                                "done": ("✓", "good")}
# The last lines of the output that are shown where the installation did not finish.
TAIL_LINES: int = 14


@dataclass(frozen=True)
class Palette:
    """The colours both front ends draw with, as "#RRGGBB"."""

    back: str
    panel: str
    card: str
    edge: str
    text: str
    dim: str
    cream: str
    blue: str
    blue_active: str
    pale: str
    good: str
    warn: str
    bad: str


PALETTE: Palette = Palette(**SETTINGS["palette"])


class WatcherOptions(TypedDict, total=False):
    """The options the watcher was installed with last time, as autostart keeps them."""

    game_hero: str | None
    voices: int  # 0: what suits the card that is in use


def gb(size: float) -> str:
    """Write a size as people read it: "14.8 GB", "330 MB"."""
    return f"{size / 1e9:.1f} GB" if size >= 0.95e9 else f"{size / 1e6:.0f} MB"


def card_memory(size: float) -> str:
    """Write a graphics card's memory as it is sold, in powers of two: 23.98 GiB is a 24 GB card."""
    return f"{size / 2**30:.0f} GB" if size >= 2**30 else f"{size / 2**20:.0f} MB"


def ram_size(size: float) -> str:
    """Write a PC's memory as it is sold: the system keeps a little of 32 GB for itself and reports 30.6."""
    return f"{-(-size // 2**31) * 2:.0f} GB"


@dataclass
class Facts:
    """What was found on this machine before anything is asked.

    Attributes
    ----------
    free : int
        Bytes left on the disk this copy of the mod is on.
    training : bool
        A voice is being trained or measured here right now.
    engine_part : str
        The card's chip, if the engine is there but was installed for another card.
    states : dict[str, VoiceState]
        `weights.state` of every hero.
    sizes : dict[str, int]
        Bytes to download for each hero.
    saved : WatcherOptions
        The watcher's options from last time.
    saved_heroes, saved_addon, saved_autostart, saved_train
        What `install.saved_choices` remembers from last time.
    problems : list[str]
        Each one stops the installation.
    notes : list[str]
        Worth knowing, and no more.
    """

    system: str = ""
    card: gpu.Card | None = None
    ram: int = 0
    free: int = 0
    game_dir: Path | None = None
    game_running: bool = False
    training: bool = False
    engine_installed: bool = False
    engine_part: str = ""
    addon_installed: bool = False
    can_autostart: bool = True
    states: dict[str, VoiceState] = field(default_factory=dict)
    sizes: dict[str, int] = field(default_factory=dict)
    saved: WatcherOptions = field(default_factory=dict)
    saved_heroes: list[str] | None = None
    saved_addon: bool = True
    saved_train: bool = False
    saved_autostart: bool = True
    volume: int = 100
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @classmethod
    def gather(cls, asked_gpu: str | None = None) -> Facts:
        """Look at this PC.

        Parameters
        ----------
        asked_gpu : str | None
            The make of graphics card asked for with `--gpu`, which is then
            checked even where the engine is installed already.
        """
        facts = cls(system=system_name(), ram=psutil.virtual_memory().total,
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
                # engine.choose_gpu's own words name terminal commands, which are no use in a window.
                facts.problems.append(NO_CARD if str(stopped).startswith("No supported graphics card")
                                      else str(stopped))
        facts.game_running = addon.game_is_running()
        facts.training = bool(add_hero.runs()) or autostart.training_is_running()
        facts.addon_installed = addon.is_installed()
        facts.can_autostart = WINDOWS or autostart.has_systemd()
        facts.states = {hero: weights.state(hero) for hero in HEROES}
        facts.sizes = weights.sizes(list(HEROES))
        facts.saved = autostart.saved_options()
        before = saved_choices()
        facts.saved_heroes, facts.saved_addon, facts.saved_autostart, facts.saved_train = (
            before["heroes"], before["addon"], before["autostart"], before["train"])
        facts.volume = addon.volume()
        facts.notes = machine_notes(facts)
        return facts

    @property
    def first_time(self) -> bool:
        """Whether nothing of the mod is installed here yet."""
        return not (self.engine_installed or self.addon_installed or self.voiced)

    @property
    def voiced(self) -> list[str]:
        """The heroes whose voice is here."""
        return [hero for hero, state in self.states.items() if state != "missing"]

    @property
    def suited_voices(self) -> int | None:
        """How many voices suit the card that was found; None without a card."""
        return recommended_voices(self.card.total) if self.card else None

    @property
    def small_for_training(self) -> bool:
        """Whether the card that was found has less memory than training needs."""
        return self.card is not None and self.card.total < TRAIN_CARD - CARD_SLACK_BYTES

    def is_here(self, hero: str) -> bool:
        """Tell whether the hero's voice is here, downloaded or trained."""
        return self.states.get(hero, "missing") != "missing"


def system_name() -> str:
    """Name the operating system as its user knows it."""
    if WINDOWS:
        return f"Windows {11 if sys.getwindowsversion().build >= 22000 else platform.release()}"
    try:
        return platform.freedesktop_os_release().get("PRETTY_NAME") or "Linux"
    except OSError:
        return platform.system()


def machine_notes(facts: Facts) -> list[str]:
    """Say what is worth knowing about this PC before installing, none of which stops it."""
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
    if facts.card and facts.card.total < LEAST_CARD - CARD_SLACK_BYTES:
        notes.append(f"This graphics card has {card_memory(facts.card.total)} of memory. The voices share it with "
                     f"the game and are made for {card_memory(LEAST_CARD)} and more, so the game may run short.")
    if facts.ram < LEAST_RAM - RAM_SLACK_BYTES:
        notes.append(f"This PC has {ram_size(facts.ram)} of memory (RAM); {card_memory(LEAST_RAM)} is what the "
                     "mod is made for.")
    if not facts.can_autostart:
        notes.append("Starting with the game needs systemd's user services, which this system lacks: "
                     "start `uv run dlv-chat` yourself before the game.")
    return notes


def found(facts: Facts) -> list[tuple[str, str]]:
    """Give the welcome page's table: what was found, as (what, value) rows."""
    card = facts.card
    voices = len(facts.voiced)
    return [
        ("System", facts.system),
        ("Graphics card", f"{card.name}, {card_memory(card.total)}" if card else "none found"),
        ("Memory (RAM)", ram_size(facts.ram)),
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
    """One line of the voices checklist: a hero, with every voice the hero has.

    Attributes
    ----------
    heroes : tuple[str, ...]
        Codenames; the first one names the row.
    state : VoiceState
        The least finished state among its voices.
    size : int
        Bytes that ticking it downloads.
    note : str
        What the checklist says beside the name, where the voices are downloaded.
    """

    heroes: tuple[str, ...]
    name: str
    state: VoiceState
    size: int
    note: str

    @property
    def key(self) -> str:
        """The codename the row is known by."""
        return self.heroes[0]


STATE_NOTES: dict[VoiceState, str] = {"current": "installed", "own": "trained here", "behind": "update, {size}",
                                      "missing": "{size}"}
# From the least finished to the most: a row with several voices takes the state of its least finished one.
STATE_ORDER: tuple[VoiceState, ...] = ("missing", "behind", "own", "current")


def hero_rows(facts: Facts) -> list[HeroRow]:
    """Give the checklist, by name; a hero with two voices (Sinclair) is one row."""
    rows, others = [], {other for hero in HEROES.values() for other in hero.get("other_speakers", ())}
    for hero, entry in HEROES.items():
        if hero in others:
            continue
        group = (hero, *entry.get("other_speakers", ()))
        state = min((facts.states.get(each, "missing") for each in group), key=STATE_ORDER.index)
        size = sum(facts.sizes.get(each, weights.VOICE_DOWNLOAD) for each in group
                   if facts.states.get(each, "missing") in ("missing", "behind"))
        name = entry.get("game_name", entry["name"]) + (f" ({len(group)} voices)" if len(group) > 1 else "")
        rows.append(HeroRow(group, name, state, size, STATE_NOTES[state].format(size=gb(size))))
    return sorted(rows, key=lambda row: row.name.removeprefix("The ").lower())


def ticked_at_first(facts: Facts, rows: list[HeroRow]) -> set[str]:
    """Give the rows that start ticked: all of them, or the ones chosen last time; what is here stays ticked."""
    if facts.saved_heroes is None:
        return {row.key for row in rows}
    return {row.key for row in rows if row.state != "missing" or set(row.heroes) & set(facts.saved_heroes)}


def heroes_of(rows: list[HeroRow], ticked: set[str]) -> list[str] | None:
    """Give the codenames behind the ticked rows; None when every row is ticked, which is "all"."""
    if all(row.key in ticked for row in rows):
        return None
    return [hero for row in rows if row.key in ticked for hero in row.heroes]


def to_download(rows: list[HeroRow], ticked: set[str], train: bool = False) -> int:
    """Give the bytes of voices that the ticked rows download; none where the voices are trained here."""
    return 0 if train else sum(row.size for row in rows if row.key in ticked)


def to_train(facts: Facts, rows: list[HeroRow], ticked: set[str]) -> list[str]:
    """Give the voices that the ticked rows leave to train: those that are not here.

    A voice that is here, downloaded or trained, is left as it is.
    """
    return [hero for row in rows if row.key in ticked for hero in row.heroes if not facts.is_here(hero)]


def kept_unticked(rows: list[HeroRow], ticked: set[str]) -> int:
    """Count the rows that are unticked and yet have a voice here, which stays."""
    return sum(1 for row in rows if row.key not in ticked and row.state != "missing")


def row_note(row: HeroRow, train: bool = False) -> str:
    """Give what the checklist says beside a hero; where the voices are trained here, nothing is downloaded."""
    if not train:
        return row.note
    return {"missing": "to train", "behind": "installed"}.get(row.state, row.note)


def train_warning(facts: Facts, voices: int) -> str:
    """Say what someone has to know before choosing to train: how long, and on what."""
    time = (f"about {TRAIN_MINUTES} minutes for each voice, {training_time(voices)} for the {voices} ticked here"
            if voices > 1 else f"about {TRAIN_MINUTES} minutes for a voice")
    text = (f"Training takes a long time: {time}, with the PC left on and Deadlock closed. It needs a large "
            f"graphics card, {card_memory(TRAIN_CARD)} of video memory or more. Nothing is downloaded, and voices "
            "that are here already are left as they are.")
    if facts.small_for_training:
        text += (f" This card has {card_memory(facts.card.total)}: training is likely to stop for lack of "
                 "video memory.")
    elif not facts.card:
        text += " No graphics card was found here."
    return text


def training_offer(voices: int) -> str:
    """Say, on the last page, what is still to train, and that it starts here."""
    return (f"{voices} voice{'s are' if voices != 1 else ' is'} still to be trained on this PC, "
            f"{training_time(voices)}. Until then {'those heroes are' if voices != 1 else 'that hero is'} not "
            "spoken in the game. Start the training here, or later by running the installer again.")


def voices_totals(facts: Facts, rows: list[HeroRow], ticked: set[str], train: bool = False) -> tuple[str, str]:
    """Give the two lines under the checklist.

    Returns
    -------
    tuple[str, str]
        What is ticked and what it comes to, and a word on what was unticked,
        which is "" where nothing that is installed was.
    """
    size = to_download(rows, ticked, train)
    if train:
        voices = len(to_train(facts, rows, ticked))
        does = f"{voices} to train, {training_time(voices)}" if voices else "nothing to train"
    else:
        does = f"{gb(size)} to download" if size else "nothing to download"
    kept = kept_unticked(rows, ticked)
    return (f"{len(ticked)} of {len(rows)} ticked   {does}   {gb(facts.free)} free",
            f"{kept} unticked {'are' if kept != 1 else 'is'} installed and stay{'' if kept != 1 else 's'}: "
            "nothing is deleted" if kept else "")


@dataclass(frozen=True)
class MenuLine:
    """One choice of how many voices to keep on the graphics card.

    Attributes
    ----------
    cards : str
        Which cards it is for.
    memory : str
        The video memory it takes.
    """

    voices: int
    label: str
    cards: str
    memory: str
    recommended: bool = False

    @property
    def detail(self) -> str:
        """The cards it is for and the memory it takes, as one phrase."""
        takes = f"takes {self.memory} of video memory"
        return f"{self.cards}, {takes}" if self.cards else takes


def memory_taken(voices: int) -> str:
    """Write the video memory this many voices take, such as "about 6.3 GB"."""
    return f"about {voices_memory(voices) / 2**30:.1f} GB"


def voices_menu(facts: Facts) -> tuple[list[MenuLine], int]:
    """Give the menu's lines, and how many voices it starts on: as last time, else what suits the card."""
    suits = facts.suited_voices
    lines = [MenuLine(voices, label, TIER_CARDS[voices], memory_taken(voices), voices == suits)
             for voices, label in TIER_LABELS.items()]
    before = facts.saved.get("voices") or None  # 0: what suits the card, whichever is in use
    if before is not None and before not in TIER_LABELS:
        lines.append(MenuLine(before, f"Your setting: {plural(before, 'voice')}", "", memory_taken(before)))
    return lines, before if before is not None else suits if suits is not None else FULL_MATCH_VOICES


def unknown_hero_choices() -> list[tuple[str, str]]:
    """Give the choices for a player whose hero is not known, as (label, codename), by name.

    The first one, with "" for a codename, is not speaking such a player at all.
    """
    return [("is not spoken", ""), *((f"speaks as {entry['name']}", hero)
                                     for hero, entry in sorted(HEROES.items(), key=lambda item: item[1]["name"]))]


@dataclass
class Choices:
    """What the wizard's pages come to.

    Attributes
    ----------
    heroes : list[str] | None
        The heroes whose voices are wanted; None is all of them.
    suits : int | None
        How many voices suit this card. Where that number is the one chosen,
        the number follows whichever card is in use later.
    game_hero : str | None
        The voice for a player whose hero is not known; None for not speaking them.
    volume : int | None
        None leaves it as it is.
    train : bool
        True where the voices are trained here, and none is downloaded.
    """

    heroes: list[str] | None = None
    voices: int = FULL_MATCH_VOICES
    suits: int | None = None
    game_hero: str | None = None
    volume: int | None = None
    autostart: bool = True
    addon: bool = True
    gpu: str | None = None
    train: bool = False

    @classmethod
    def at_first(cls, facts: Facts, args: argparse.Namespace | None = None) -> Choices:
        """Give the choices before anything is touched: as last time, with the command line's on top."""
        chosen = cls(voices=voices_menu(facts)[1], game_hero=facts.saved.get("game_hero"),
                     suits=facts.suited_voices, autostart=facts.can_autostart and facts.saved_autostart,
                     addon=facts.saved_addon, train=facts.saved_train)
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
    """Give the plain installer's command line, told everything, so that it asks nothing."""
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
    """The review page: what pressing Install does.

    Attributes
    ----------
    lines : list[tuple[str, str]]
        (what, how much or how); a line that carries on the one above has "" for what.
    voices : int
        Bytes of voices to download.
    disk : int
        Bytes the disk has to take in all.
    short : bool
        The disk is too small for it.
    """

    lines: list[tuple[str, str]]
    voices: int
    disk: int
    short: bool


def summary(facts: Facts, rows: list[HeroRow], ticked: set[str], choices: Choices) -> Summary:
    """Work out what installing with these choices does, and the disk space it takes."""
    fetch = [] if choices.train else [row for row in rows if row.key in ticked and row.size]
    voices = to_download(rows, ticked, choices.train)
    missing = to_train(facts, rows, ticked)  # their lines are taken from the game, whichever way the voice comes
    training = missing if choices.train else []
    engine_size = 0 if facts.engine_installed else ENGINE_PART_BYTES if facts.engine_part else ENGINE_BYTES
    disk = engine_size + voices + len(missing) * LINES_BYTES
    if training:
        disk += len(training) * TRAINED_BYTES + TRAINING_SPARE_BYTES
    kept = kept_unticked(rows, ticked)
    lines = [("Speech engine", "up to date" if facts.engine_installed
              else f"add the part for this graphics card, about {gb(ENGINE_PART_BYTES)}" if facts.engine_part
              else f"download and set up, about {gb(ENGINE_BYTES)} on disk")]
    if choices.train:
        lines.append(("Voices", f"none downloaded: {len(training)} to train on this PC, "
                                f"{training_time(len(training))}; you start it at the end"
                      if training else "none downloaded, and none to train: every ticked hero has a voice"))
        if training:
            lines.append(("Training", f"needs a large graphics card, {card_memory(TRAIN_CARD)} of video memory or more"
                          + (f": this one has {card_memory(facts.card.total)}, so it is likely to stop for lack of it"
                             if facts.small_for_training else "") + "; the PC left on, and Deadlock closed"))
        here = sum(1 for row in rows if row.key in ticked for hero in row.heroes if facts.is_here(hero))
        if here and training:
            lines.append(("", f"{here} ticked voice{'s are' if here != 1 else ' is'} already here and "
                              f"{'are' if here != 1 else 'is'} left as {'they are' if here != 1 else 'it is'}"))
    else:
        lines.append(("Voices", f"download {len(fetch)}, {gb(voices)}" if fetch else "nothing to download"))
    if kept:
        lines.append(("", f"{kept} unticked voice{'s are' if kept != 1 else ' is'} already here and "
                          f"stay{'' if kept != 1 else 's'}: nothing is deleted"))
    lines.append(("Heroes' lines", "taken from your own copy of the game"))
    lines.append(("Voices kept loaded", f"{choices.voices}, {memory_taken(choices.voices)} of video memory"))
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
    """The installation is over, with this exit code."""

    code: int


Event = Step | Line | Now

# Lines of the installer's output that say how far a step is: the engine's own steps (engine.py),
# the heroes' lines as they are counted (install.get_lines), and a voice dealt with (weights.py).
ENGINE_PART_LINE: re.Pattern[str] = re.compile(r"^== (\d+)/(\d+) ")
COUNTED_LINE: re.Pattern[str] = re.compile(r"^\[(\d+)/(\d+)\] ")
VOICE_LINE: re.Pattern[str] = re.compile(r"^  \S.*? (downloaded \(|up to date$|kept: |not in this release$)")


class Progress:
    """Follows the plain installer's output: which step it is on, how far along, what it reported.

    Attributes
    ----------
    step : int
        The step's place in STEPS; -1 before the first, len(STEPS) for the closing report.
    share : float
        How much of that step is done, 0 to 1.
    report : list[str]
        The lines of the closing report.
    last : deque[str]
        The last lines of the output, for the page that says what went wrong.
    voices : int
        How many voices are to be downloaded, which is what the voices step is measured by.
    """

    def __init__(self, voices: int = 0) -> None:
        self.step = -1
        self.share = 0.0
        self.report: list[str] = []
        self.last: deque[str] = deque(maxlen=40)
        self.voices, self.fetched = max(voices, 1), 0
        self.reported = False  # the report is over: what follows is for someone at a terminal
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.held = ""

    @property
    def fraction(self) -> float:
        """How much of the whole installation is done, 0 to 1."""
        return min(1.0, max(0.0, (self.step + self.share) / len(STEPS))) if self.step >= 0 else 0.0

    def feed(self, data: bytes) -> list[Event]:
        """Give what `data`, the next piece of output, amounts to."""
        events: list[Event] = []
        self.held += self.decoder.decode(data)
        # A line ends with \n, on Windows with \r\n. A \r by itself rewrites the line: a download's
        # progress. One at the very end is kept back, since its \n may come with the next piece.
        *whole, self.held = re.split(r"(?<=\n)|(?<=\r)(?!\n|\Z)", self.held)
        for piece in whole:
            text = piece.rstrip("\r\n")
            if piece.endswith("\r") or not text.strip():
                if text.strip():
                    events.append(Now(text.strip()))
                continue
            events += self.read_line(text)
        return events

    def close(self) -> list[Event]:
        """Give what the output's unfinished last line amounts to, now that no more is coming."""
        rest, self.held = self.held, ""
        return self.read_line(rest) if rest.strip() and not rest.endswith("\r") else []

    def read_line(self, text: str) -> list[Event]:
        """Take in one finished line of output."""
        self.last.append(text)
        if text.startswith("== ") and text[3:] in (*STEPS, REPORT):
            self.step = len(STEPS) if text[3:] == REPORT else STEPS.index(text[3:])
            self.share = 0.0
            return [Step(self.step, text[3:])]
        if self.step == len(STEPS):
            self.reported = self.reported or text.startswith(TRAIN_HINT)
            if not self.reported:
                self.report.append(text)
        elif part := ENGINE_PART_LINE.match(text) or COUNTED_LINE.match(text):
            self.share = (int(part[1]) - 1) / max(int(part[2]), 1)
        elif self.step == 1 and VOICE_LINE.match(text):
            self.fetched += 1
            self.share = min(1.0, self.fetched / self.voices)
        return [Line(text)]


class Runner:
    """The installation: the plain installer as a child process, its output as events.

    `events()` is read from a thread of the front end's own; `stop()` may be
    called from any other and ends the child with everything it started.

    Parameters
    ----------
    arguments : list[str]
        The command line to run, as `command` makes it.
    voices : int
        How many voices it downloads, for measuring that step.
    log : Path
        Where everything the child prints is kept.
    """

    def __init__(self, arguments: list[str], voices: int = 0, log: Path = LOG, cwd: Path = PROJECT_ROOT) -> None:
        self.arguments, self.log, self.cwd = arguments, log, cwd
        self.progress = Progress(voices)
        self.code: int | None = None
        self.stopped = False
        self.child: subprocess.Popen[bytes] | None = None
        self.lock = threading.Lock()

    def events(self) -> Iterator[Event | Done]:
        """Run the installer and give what happens as it happens, ending with a `Done`."""
        environment = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1",
                       "COLUMNS": "100", "NO_COLOR": "1"}
        self.log.parent.mkdir(parents=True, exist_ok=True)
        with self.log.open("wb") as log:
            with self.lock:  # so that a stop() at this very moment either prevents the start or finds the child
                if not self.stopped:
                    self.child = subprocess.Popen(self.arguments, cwd=self.cwd, env=environment,
                                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                  stderr=subprocess.STDOUT, **background())
            if self.child is None:
                self.code = 1
                yield Done(1)
                return
            while data := self.child.stdout.read1(65536):
                log.write(data)
                log.flush()
                yield from self.progress.feed(data)
            yield from self.progress.close()
            self.child.stdout.close()
            self.code = self.child.wait()
        yield Done(self.code)

    def stop(self) -> None:
        """End the installer and everything it started; one that has not begun never does."""
        with self.lock:
            self.stopped = True
            child = self.child
        if child is not None and child.poll() is None:
            stop_tree(child, grace=5.0)

    @property
    def failed_step(self) -> str:
        """The step it stopped in, for the page that says what went wrong."""
        step = self.progress.step
        return REPORT if step >= len(STEPS) else STEPS[step] if step >= 0 else "Getting started"


RunnerFactory = Callable[[list[str], int], Runner]
TrainingStarter = Callable[[list[str]], tuple[bool, str]]


@dataclass(frozen=True)
class Outcome:
    """What the last page says: how the installation, or starting the training, ended.

    Attributes
    ----------
    ok : bool
        Whether it went well, which decides the headline's sign and colour.
    headline : str
        The page's headline, without a sign.
    paragraphs : list[tuple[str, Emphasis]]
        The text under it, each paragraph with how it is to stand out.
    """

    ok: bool
    headline: str
    paragraphs: list[tuple[str, Emphasis]]


class Session:
    """The wizard's state from its first page to its last, for a front end to hold and draw.

    It knows which page is shown, what is ticked and chosen, which buttons the
    page has and what they say, how far the installation is, and what the last
    page says. A front end keeps `page`, `ticked` and `choices` in step with
    what its user does, and draws what the session answers.

    Parameters
    ----------
    facts : Facts
        What was found on this PC.
    args : argparse.Namespace | None
        The installer's command line, whose choices go on top of last time's.
    make_runner : RunnerFactory | None
        What makes the runner from a command line and the number of voices to
        download: `Runner` itself, unless a test replays an installation.
    start : TrainingStarter
        What starts the training at the end.

    Attributes
    ----------
    ticked : set[str]
        The keys of the ticked rows of the voices checklist.
    menu : list[MenuLine]
        The choices of how many voices to keep loaded.
    step_states : dict[str, StepState]
        How far each of STEPS is.
    began : bool
        The installation was started, so something may have changed.
    code : int | None
        The installer's exit code, once it is over.
    training : list[str]
        The voices left to train, once the rest is installed.
    training_said : str
        What starting the training came to, if it was started.
    """

    def __init__(self, facts: Facts, args: argparse.Namespace | None = None,
                 make_runner: RunnerFactory | None = None, start: TrainingStarter = start_training) -> None:
        self.facts = facts
        self.rows: list[HeroRow] = hero_rows(facts)
        self.ticked: set[str] = ticked_at_first(facts, self.rows)
        if args is not None and args.hero:
            self.ticked = {row.key for row in self.rows if "all" in args.hero or set(row.heroes) & set(args.hero)}
        self.choices: Choices = Choices.at_first(facts, args)
        self.menu: list[MenuLine] = voices_menu(facts)[0]
        if self.choices.voices not in [line.voices for line in self.menu]:  # --voices N, off the menu
            self.facts.saved = {**facts.saved, "voices": self.choices.voices}
            self.menu = voices_menu(self.facts)[0]
        self.make_runner: RunnerFactory = make_runner or Runner
        self.start = start
        self.runner: Runner | None = None
        self.page: Page = "welcome"
        self.step_states: dict[str, StepState] = dict.fromkeys(STEPS, "waiting")
        self.began = False
        self.code: int | None = None
        self.training: list[str] = []
        self.training_said = ""

    # Which buttons the page has, and where they lead.

    @property
    def can_go_back(self) -> bool:
        """Whether the page has a Back button."""
        return self.page in BACK_PAGES

    @property
    def can_go_on(self) -> bool:
        """Whether the page has its main button: not while installing, nor past a problem that stops it."""
        return self.page != "progress" and not (self.page == "welcome" and bool(self.facts.problems))

    @property
    def can_leave(self) -> bool:
        """Whether the page has the button that quits, or stops the installation."""
        return self.page != "done"

    @property
    def offers_training(self) -> bool:
        """Whether the page has the button that starts the training."""
        return self.page == "done" and bool(self.training) and not self.training_said

    @property
    def next_label(self) -> str:
        """What the main button says on this page."""
        return {"review": "Install", "done": "Close"}.get(self.page, "Continue")

    @property
    def leave_label(self) -> str:
        """What the button that leaves says on this page."""
        return "Stop" if self.page == "progress" else "Quit"

    @property
    def next_page(self) -> Page:
        """The page after this one; the last page is its own."""
        return PAGES[min(PAGES.index(self.page) + 1, len(PAGES) - 1)]

    @property
    def previous_page(self) -> Page:
        """The page before this one; the first page is its own."""
        return PAGES[max(PAGES.index(self.page) - 1, 0)]

    @property
    def exit_code(self) -> int:
        """How the program ends: as the installer did, and with 1 if it never ran to its end."""
        return self.code if self.code is not None else 1

    # What the pages say.

    @property
    def to_train(self) -> list[str]:
        """The voices that the ticked rows leave to train."""
        return to_train(self.facts, self.rows, self.ticked)

    @property
    def to_fetch(self) -> int:
        """How many rows the installation downloads, which is what the runner measures the voices step by."""
        return 0 if self.choices.train else sum(1 for row in self.rows if row.key in self.ticked and row.size)

    @property
    def voices_lead(self) -> str:
        """The text over the checklist: the warning about training where that is chosen, which counts the ticks."""
        return train_warning(self.facts, len(self.to_train)) if self.choices.train else VOICES_LEAD

    @property
    def recommended_note(self) -> str:
        """The line under the menu that names the card its recommendation is for; "" where there is none."""
        if not (self.facts.card and any(line.recommended for line in self.menu)):
            return ""
        return f"{RECOMMENDED.capitalize()}: {found(self.facts)[1][1]}"

    @property
    def shown_volume(self) -> int:
        """The volume the settings page shows: as chosen, else as it is."""
        return self.choices.volume if self.choices.volume is not None else self.facts.volume

    def row_note(self, row: HeroRow) -> str:
        """Give what the checklist says beside a hero."""
        return row_note(row, self.choices.train)

    def voices_totals(self) -> tuple[str, str]:
        """Give the two lines under the checklist, as `voices_totals` does."""
        return voices_totals(self.facts, self.rows, self.ticked, self.choices.train)

    def choose_volume(self, volume: int) -> None:
        """Take the volume from the settings page, kept within 0 to 100; one that changes nothing is not set."""
        volume = max(0, min(100, volume))
        self.choices.volume = volume if volume != self.facts.volume else None

    def plan(self) -> Summary:
        """Give the review page, for the rows as they are ticked and the choices as they stand."""
        self.choices.heroes = heroes_of(self.rows, self.ticked)
        return summary(self.facts, self.rows, self.ticked, self.choices)

    # Installing, and what came of it.

    def begin(self) -> Runner:
        """Make the runner for what was chosen; the front end shows the progress page and reads its events."""
        self.began = True
        self.choices.heroes = heroes_of(self.rows, self.ticked)
        self.training = self.to_train if self.choices.train else []
        self.runner = self.make_runner(command(self.choices), self.to_fetch)
        return self.runner

    def step_began(self, event: Step) -> None:
        """Mark the steps before this one as done, and this one as running."""
        for index, step in enumerate(STEPS):
            self.step_states[step] = "done" if index < event.index else "running" if index == event.index else "waiting"

    def ended(self, code: int) -> Outcome:
        """Take in how the installation ended, and give what the last page says about it."""
        self.code = code
        runner = self.runner
        if code == 0:
            return Outcome(True, "Installed", [
                ("\n".join(runner.progress.report), ""),
                (training_offer(len(self.training)), "warn") if self.training else (PLAY_NOW, "bold"),
                (LOUDNESS_HELP, ""), (RUN_AGAIN, "dim")])
        self.training = []
        step = runner.failed_step
        return Outcome(False, f"Stopped during \"{step}\"" if runner.stopped else f"\"{step}\" did not finish", [
            ("\n".join(list(runner.progress.last)[-TAIL_LINES:]), "dim"), (LOG_HELP, ""), (RETRY_HELP, "bold")])

    def start_training(self) -> Outcome:
        """Start training the voices that were left to train, and give what the last page says of it.

        Where it could not be started (the game is running, say), the button
        stays, for when that is put right.
        """
        started, said = self.start(self.training)
        if not started:
            return Outcome(False, "The training was not started",
                           [(said, ""), (training_offer(len(self.training)), "dim")])
        self.training_said = said
        first, _, rest = said.partition("\n")
        return Outcome(True, "Installed, and training", [(first, "bold"), (rest, "")])

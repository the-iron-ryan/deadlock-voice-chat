"""The heroes you can chat as, and what shapes each one's delivery.

The table itself, with the meaning of every field and the reason behind each
hero's values, is `config/heroes.yaml`; this module loads it into `HEROES`.
"""

from __future__ import annotations

import copy
from typing import Any, TypedDict

from . import config


class Hero(TypedDict, total=False):
    """One hero's entry in `HEROES`; `config/heroes.yaml` says what each field does."""

    name: str
    game_name: str
    other_speakers: list[str]
    default_reference: str | list[str]
    forceful_reference: str | list[str]
    shouted_reference: str | list[str]
    sentence_pause: float
    comma_retries: int
    speed: float
    temperature: float
    top_k: int
    gpt_epochs: int
    train_slowest: float
    echo: bool
    laugh: str
    effect_clips: list[str]


class Sampling(TypedDict):
    """How freely the prosody half picks each next sound."""

    temperature: float
    top_k: int


SETTINGS: dict[str, Any] = config.load("heroes")

DEFAULT_SPEED: float = SETTINGS["defaults"]["speed"]
DEFAULT_TEMPERATURE: float = SETTINGS["defaults"]["temperature"]
DEFAULT_TOP_K: int = SETTINGS["defaults"]["top_k"]

# Keyed by codename, in the order heroes are listed everywhere. A copy, because
# tests patch it and the loaded file is shared.
HEROES: dict[str, Hero] = copy.deepcopy(SETTINGS["heroes"])


def speakers(hero: str) -> list[str]:
    """Give the voices a hero's chat messages may be spoken in: its own, then its `other_speakers`."""
    return [hero, *HEROES.get(hero, {}).get("other_speakers", [])]


def speed(hero: str) -> float:
    """Give the hero's `speed` setting, or the default when it is not set."""
    return float(HEROES.get(hero, {}).get("speed", DEFAULT_SPEED))


def sampling(hero: str) -> Sampling:
    """Give the hero's `temperature` and `top_k`, as keyword arguments for `GsvServer.takes`."""
    entry = HEROES.get(hero, {})
    return {"temperature": float(entry.get("temperature", DEFAULT_TEMPERATURE)),
            "top_k": int(entry.get("top_k", DEFAULT_TOP_K))}

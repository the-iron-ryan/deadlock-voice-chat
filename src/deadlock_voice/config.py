"""Loads the mod's settings and data tables from the YAML files in `config/`.

Everything a person might reasonably want to tune or bump (hero tables, word
lists, version pins, timings, sizes) lives in those files, so that Python
holds only the logic that uses them.
"""

from __future__ import annotations

import functools
from typing import Any

import yaml

from .paths import CONFIG_DIR, TEMPLATES_DIR


@functools.cache
def load(name: str) -> dict[str, Any]:
    """Read one configuration file.

    Parameters
    ----------
    name : str
        The file's name without its extension, such as ``"heroes"``.

    Returns
    -------
    dict[str, Any]
        The parsed file, read once and then shared, so treat it as read-only.
    """
    return yaml.safe_load((CONFIG_DIR / f"{name}.yaml").read_text(encoding="utf-8"))


def words(text: str) -> tuple[str, ...]:
    """Split a block of space-separated words from a config file.

    Word lists are written as one block of text because YAML would otherwise
    read bare entries such as ``no``, ``yes`` and ``on`` as booleans.
    """
    return tuple(text.split())


def template(name: str) -> str:
    """Read a raw text template, such as the systemd unit, from `assets/templates/`."""
    return (TEMPLATES_DIR / name).read_text(encoding="utf-8")

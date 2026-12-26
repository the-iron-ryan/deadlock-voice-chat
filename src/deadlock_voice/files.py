"""Reading and writing the small JSON files the mod keeps its state in."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any


def read_json(path: Path, default: Any = None, strict: bool = True) -> Any:
    """Read a JSON file, giving `default` when the file is not there.

    A file that is there but cannot be read as JSON raises `ValueError`, so
    that a damaged file is never mistaken for a missing one; with `strict` off
    it gives `default` as well.
    """
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except ValueError:  # not JSON, or not UTF-8
        if strict:
            raise
        return default


def write_json(path: Path, data: Any) -> None:
    """Write `data` as indented JSON, creating the folder if it is not there yet."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def read_jsonl(path: Path, missing_ok: bool = False) -> list[dict[str, Any]]:
    """Read a file with one JSON object on each line.

    A missing file raises `FileNotFoundError`, or is an empty list with `missing_ok`.
    """
    if missing_ok and not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line.strip()]


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    """Write one JSON object on each line, creating the folder if it is not there yet."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")

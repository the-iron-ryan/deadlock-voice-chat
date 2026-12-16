#!/usr/bin/env bash
# The same as `uv run dlv-install`, which works on Windows too (src/deadlock_voice/install.py).
cd "$(dirname "${BASH_SOURCE[0]}")/.." && exec uv run dlv-install "$@"

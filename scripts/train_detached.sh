#!/usr/bin/env bash
# Run a long job detached from the terminal that started it.
#
#   scripts/train_detached.sh <name> <command...>
#
# Output goes to data/logs/<name>.log; the last line is "exit=<code>" when the
# job is over. data/logs/<name>.pid holds its process id while it runs.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
name="$1"; shift
mkdir -p "$ROOT/data/logs"
log="$ROOT/data/logs/$name.log"
cd "$ROOT"
PYTHONUNBUFFERED=1 setsid nohup bash -c '"$@" > "$0" 2>&1; echo "exit=$?" >> "$0"' "$log" "$@" \
    > /dev/null 2>&1 < /dev/null &
echo $! > "$ROOT/data/logs/$name.pid"
echo "started $name (pid $!), log: $log"

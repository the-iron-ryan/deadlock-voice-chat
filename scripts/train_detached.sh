#!/usr/bin/env bash
# Run a long job detached from the terminal that started it, and keep the
# machine awake until it ends.
#
#   scripts/train_detached.sh <name> <command...>
#
# Output goes to data/logs/<name>.log; the last line is "exit=<code>" when the
# job is over. data/logs/<name>.pid holds its process id while it runs.
#
# While the job runs it holds a systemd inhibitor lock against sleep, idle
# actions and the lid switch (`systemd-inhibit --list` shows it). A "sleep"
# lock alone is not enough on a laptop: closing the lid, or the desktop
# session dying with the lid already closed, suspends regardless of it.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
name="$1"; shift
mkdir -p "$ROOT/data/logs"
log="$ROOT/data/logs/$name.log"
cd "$ROOT"

awake=()
if command -v systemd-inhibit > /dev/null; then
    awake=(systemd-inhibit --what=sleep:idle:handle-lid-switch --mode=block
           --who="Voice model training" --why="$name is running (scripts/train_detached.sh)")
fi

PYTHONUNBUFFERED=1 setsid nohup "${awake[@]}" \
    bash -c '"$@" > "$0" 2>&1; echo "exit=$?" >> "$0"' "$log" "$@" \
    > /dev/null 2>&1 < /dev/null &
echo $! > "$ROOT/data/logs/$name.pid"
echo "started $name (pid $!), log: $log"

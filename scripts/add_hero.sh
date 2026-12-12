#!/usr/bin/env bash
# Train a hero and get it talking, unattended.
#
#   scripts/add_hero.sh <codename> [--gpt-only] [--check-only]
#
#   1. dlv-train                   (retried once with a smaller batch if it fails;
#                                   only the half that failed is redone)
#   2. dlv-eval --audition --apply (tries reference clips, saves the best)
#   3. dlv-eval --name auto        (pauses, intensity, similarity, word errors)
#
# The audition picks its candidates by measurement alone. To have it also try
# clips chosen for the character (a line that sounds like who the hero is),
# list their ids in data/dataset/<codename>/also.txt before step 2 starts, one
# per line; `a+b` tries two clips joined. The file can be written while step 1
# runs: the measurements it needs (labels.json) are there after a few minutes.
#
# --gpt-only retrains just the prosody half of a hero that is already trained;
# --check-only skips training. Each step logs to data/logs/<step>_<hero>.log,
# data/logs/status.txt gets a line when each starts and ends, and
# data/logs/done_<hero> appears at the end. The hero still has to be added to
# src/deadlock_voice/heroes.py to show up in the chat page.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
hero="$1"; shift
mode="${1:-}"
mkdir -p data/logs
rm -f "data/logs/done_$hero"
status=data/logs/status.txt

step() {
    local name=$1; shift
    echo "$(date '+%m-%d %H:%M') start $name" >> "$status"
    "$@" > "data/logs/$name.log" 2>&1
    local code=$?
    echo "$(date '+%m-%d %H:%M') end   $name exit=$code" >> "$status"
    return $code
}

case "$mode" in
    --gpt-only) step "gpt_$hero" uv run dlv-train --hero "$hero" --gpt-only ;;
    --check-only) ;;
    *)
        started=$(mktemp)
        if ! step "train_$hero" uv run dlv-train --hero "$hero"; then
            if [ "models/$hero/sovits.pth" -nt "$started" ]; then
                # The long half finished; only the prosody half is missing.
                step "gpt_$hero" uv run dlv-train --hero "$hero" --gpt-only --gpt-batch-size 6
            else
                step "train_${hero}_retry" uv run dlv-train --hero "$hero" --batch-size 6
            fi
        fi
        rm -f "$started" ;;
esac

if [ -f "models/$hero/sovits.pth" ] && [ -f "models/$hero/gpt.ckpt" ]; then
    also=$(grep -v '^#' "data/dataset/$hero/also.txt" 2> /dev/null | tr -s ' \n' ',,' | sed 's/^,//; s/,$//')
    step "audition_$hero" uv run dlv-eval --hero "$hero" --audition --apply ${also:+--also "$also"}
    step "eval_$hero" uv run dlv-eval --hero "$hero" --name auto
else
    echo "$(date '+%m-%d %H:%M') SKIP  $hero: no trained weights" >> "$status"
fi
touch "data/logs/done_$hero"

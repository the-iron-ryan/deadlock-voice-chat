#!/usr/bin/env bash
# Run queued jobs one at a time, in name order: the GPU does one thing at once.
#
#   scripts/train_detached.sh queue scripts/run_queue.sh
#
# A job is a shell script in data/queue/. Drop one in at any time, also while
# the queue is running; a number prefix sets its place in line
# (20-priest.sh runs before 30-viscous.sh). Each job's output goes to
# data/logs/job_<name>.log and it moves to data/queue/done/ when it ends. The
# runner stops when nothing is left.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
mkdir -p data/queue/done data/logs
status=data/logs/status.txt

while true; do
    job=$(find data/queue -maxdepth 1 -name '*.sh' | sort | head -n 1)
    [ -z "$job" ] && break
    name=$(basename "$job" .sh)
    echo "$(date '+%m-%d %H:%M') JOB   $name" >> "$status"
    bash "$job" > "data/logs/job_$name.log" 2>&1
    echo "$(date '+%m-%d %H:%M') JOB   $name finished exit=$?" >> "$status"
    mv "$job" data/queue/done/
done
echo "$(date '+%m-%d %H:%M') queue empty" >> "$status"

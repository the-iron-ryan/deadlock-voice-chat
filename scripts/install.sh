#!/usr/bin/env bash
# Put the mod into the game, or bring an installed one up to date.
#
#   scripts/install.sh [--game-hero CODENAME] [--volume N] [--voices N] [--no-autostart]
#
# Run it after anything changes: a Deadlock update, `git pull`, a newly trained
# voice, an edit to heroes.py. It can be run as often as you like, and it
# remembers the options from last time.
#
#   1. the project's own programs               uv sync
#   2. the add-on, built from your game's files  dlv-addon build + install
#                                                (only with the game closed: it
#                                                reads these files at start)
#   3. starting with the game                    dlv-autostart install, which
#                                                also restarts the watcher: how
#                                                new code and voices get used
#   4. a report: what is installed and which voices the game will have
#
# --game-hero  the voice for a player whose hero is not known (a hero without a
#              trained voice, mostly); `none`, the default, leaves such
#              messages unspoken
# --volume     loudness, 0 to 100: the same setting as the slider under Audio in
#              the game's settings
# --voices     how many heroes' voices to keep on the video card at once
# --no-autostart  leave starting `dlv-chat` to you
#
# To take everything out again: uv run dlv-autostart remove; uv run dlv-addon remove
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

autostart=1
options=()
while [ $# -gt 0 ]; do
    case "$1" in
        --no-autostart) autostart=0; shift ;;
        --game-hero|--volume|--voices)
            [ $# -ge 2 ] || { echo "$1 needs a value" >&2; exit 2; }
            options+=("$1" "$2"); shift 2 ;;
        -h|--help) sed -n '2,/^set -euo/{/^set -euo/d;s/^# \{0,1\}//;p}' "$0"; exit 0 ;;
        *) echo "Unknown option: $1 (see --help)" >&2; exit 2 ;;
    esac
done

step() { printf '\n== %s\n' "$1"; }

step "Programs"
uv sync --quiet
echo "up to date"

step "Add-on"
if uv run python -c "import sys; from deadlock_voice.addon import game_is_running as r; sys.exit(0 if r() else 1)"; then
    echo "Deadlock is running, and it reads the add-on only when it starts: left as it is."
    echo "Close the game and run this again if the game or the add-on has changed."
else
    uv run dlv-addon build
    if [ -f data/addon/installed.json ]; then
        uv run dlv-addon install --yes      # already agreed to once: this is the update
    else
        uv run dlv-addon install            # explains what it changes and asks
    fi
fi

step "Starting with the game"
if [ "$autostart" = 1 ]; then
    uv run dlv-autostart install "${options[@]}"
else
    echo "skipped (--no-autostart): start it yourself with  uv run dlv-chat"
fi

step "What is installed"
uv run dlv-addon status
uv run dlv-autostart status
uv run python - <<'EOF'
from deadlock_voice.gsv import GsvServer
from deadlock_voice.heroes import HEROES
from deadlock_voice.paths import MODELS_DIR

voiced = [h for h in HEROES if GsvServer.weights(h)[2]]
missing = [HEROES[h]["name"] for h in HEROES if h not in voiced]
unlisted = sorted(p.name for p in MODELS_DIR.iterdir()
                  if p.name not in HEROES and (p / "gpt.ckpt").is_file() and (p / "sovits.pth").is_file()
                  and not p.name.startswith("ratking-"))
print(f"Voices: {len(voiced)} heroes ({', '.join(HEROES[h]['name'] for h in voiced)})")
if missing:
    print(f"No voice yet, so not spoken: {', '.join(missing)}  (uv run dlv-download, or train them)")
if unlisted:
    print(f"Trained but not set up in heroes.py, so not used: {', '.join(unlisted)}")
EOF

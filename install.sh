#!/usr/bin/env bash
# Install Deadlock Voice Chat, or change what is installed:  ./install.sh
#
# It opens a wizard in this terminal: which heroes' voices to download, how
# many to keep on the graphics card, and a review before anything is touched.
# All of it is `dlv-install` (src/deadlock_voice/install.py); this script only
# sees to it that uv, which runs the project, is there. Options go through:
#   ./install.sh --plain     no wizard: plain text, asking before the two big steps
#   ./install.sh --yes       no wizard and no questions
#   ./install.sh --gui       the wizard in a window
#   ./install.sh --help      the rest
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

find_uv() {
    local at
    for at in "$(command -v uv 2>/dev/null)" "$HOME/.local/bin/uv" "$HOME/.cargo/bin/uv" "$PWD/tools/uv/uv"; do
        if [ -n "$at" ] && [ -x "$at" ]; then
            UV=$at
            return 0
        fi
    done
    return 1
}

if ! find_uv; then
    echo "Deadlock Voice Chat is run by uv, a small program that fetches Python and the"
    echo "packages the mod needs. It was not found on this computer."
    echo
    echo "It can be installed now with its own installer (https://docs.astral.sh/uv/),"
    echo "which puts it in ~/.local/bin and adds that folder to your PATH."
    if [ ! -t 0 ]; then
        echo
        echo "Install it and run ./install.sh again:"
        echo "    curl -LsSf https://astral.sh/uv/install.sh | sh"
        exit 1
    fi
    read -r -p "Install uv now? [Y/n] " answer
    case "$answer" in
        "" | [Yy]*) ;;
        *)
            echo "Nothing was installed. Run ./install.sh again once uv is there."
            exit 1
            ;;
    esac
    if command -v curl >/dev/null 2>&1; then
        curl -LsSf https://astral.sh/uv/install.sh | sh || exit 1
    elif command -v wget >/dev/null 2>&1; then
        wget -qO- https://astral.sh/uv/install.sh | sh || exit 1
    else
        echo "Neither curl nor wget is here to download it with. Install one of them, or uv itself, and run this again."
        exit 1
    fi
    if ! find_uv; then
        echo "uv was installed, but not where this script looks. Open a new terminal and run ./install.sh again."
        exit 1
    fi
    echo
fi

exec "$UV" run dlv-install "$@"

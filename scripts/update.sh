#!/usr/bin/env bash
# Bring an installed mod up to date, asking nothing: after a Deadlock update, or with newer code.
#
# The same voices, settings and add-on as were chosen when it was installed.
# To change any of them, or to install for the first time, run ./install.sh.
exec "$(dirname "${BASH_SOURCE[0]}")/../install.sh" --update "$@"

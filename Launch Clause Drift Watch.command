#!/bin/bash
# Clause Drift Watch launcher for macOS. Double-click in Finder.
cd "$(dirname "$0")" || exit 1
PY="$(command -v python3)"
if [ -z "$PY" ]; then
  osascript -e 'display alert "Clause Drift Watch needs Python 3.10 or newer" message "Install it from https://www.python.org/downloads/ and double-click the launcher again."' >/dev/null 2>&1
  echo "Python 3.10+ is required. Download it from https://www.python.org/downloads/"
  read -r -p "Press Return to close." _; exit 1
fi
if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "Clause Drift Watch needs Python 3.10 or newer (found $("$PY" --version 2>&1)). Get it at https://www.python.org/downloads/"
  read -r -p "Press Return to close." _; exit 1
fi
if [ ! -x .venv/bin/python ] || [ requirements.txt -nt .venv/.installed ]; then
  echo "First run: setting up Clause Drift Watch (one minute)..."
  "$PY" -m venv .venv && .venv/bin/python -m pip install -q --upgrade pip && .venv/bin/python -m pip install -q -r requirements.txt && touch .venv/.installed || { echo "Setup failed."; read -r -p "Press Return to close." _; exit 1; }
fi
exec .venv/bin/python -m clausedriftwatch serve "$@"

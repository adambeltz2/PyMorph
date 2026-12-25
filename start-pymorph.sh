#!/usr/bin/env bash
# Start PyMorph Studio with one click on macOS or Linux.
set -euo pipefail
cd "$(dirname "$0")"
if [ -x ".venv/bin/python" ]; then
  PYTHON=".venv/bin/python"
elif [ -x "venv/bin/python" ]; then
  PYTHON="venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON="$(command -v python3)"
elif command -v python >/dev/null 2>&1; then
  PYTHON="$(command -v python)"
else
  echo "Python 3 was not found. Install Python 3.10 or newer, then try again." >&2
  exit 1
fi
exec "$PYTHON" app.py "$@"

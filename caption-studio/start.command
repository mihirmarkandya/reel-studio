#!/bin/bash
# Double-click to open Caption Studio (macOS, Apple Silicon)
cd "$(dirname "$0")"
PY=/opt/homebrew/bin/python3; [ -x "$PY" ] || PY=$(command -v python3)
if [ -z "$PY" ]; then echo "Python 3 is missing. Install Homebrew (https://brew.sh), then run: brew install python ffmpeg"; read -n1; exit 1; fi
if ! command -v ffmpeg >/dev/null && [ ! -x /opt/homebrew/bin/ffmpeg ] && [ ! -x bin/ffmpeg ]; then echo "ffmpeg is missing. Run: brew install ffmpeg"; read -n1; exit 1; fi
if [ ! -x .venv/bin/python ]; then
  echo "First run: installing on-device transcription and cutouts (a few minutes)…"
  "$PY" -m venv .venv && .venv/bin/pip install -q -r requirements.txt || { echo "Install failed."; read -n1; exit 1; }
fi
exec "$PY" server.py

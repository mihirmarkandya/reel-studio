#!/bin/zsh
# One-time setup on a developer Mac (the .dmg in phase c will do this for people). Needs uv: https://docs.astral.sh/uv/
set -e
cd "${0:A:h}/.."
UV=${UV:-$(command -v uv || echo ~/.local/bin/uv)}
$UV venv -q --python 3.12 .venv && $UV pip install -q --python .venv/bin/python anthropic
$UV venv -q --python 3.12 caption-studio/.venv && $UV pip install -q --python caption-studio/.venv/bin/python -r caption-studio/requirements.txt
mkdir -p caption-studio/bin
[ -e caption-studio/bin/ffmpeg ] || ln -s "$(command -v ffmpeg || echo ~/Downloads/MMAK/_browser/bin/ffmpeg)" caption-studio/bin/ffmpeg
echo "Done. The speech model (1.6 GB) downloads on first Auto-caption, or copy an existing one into caption-studio/models/."

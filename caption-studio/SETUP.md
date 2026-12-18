# Setting up Caption Studio

You need a Mac with Apple Silicon (M1 or newer) and about 3 GB of free space.

1. **Install Homebrew** if you don't have it: https://brew.sh
2. In Terminal, run: `brew install python ffmpeg`
3. **Move this "Caption Studio" folder** somewhere permanent, for example your home folder or `~/Documents`. Don't run it from inside a synced folder: it writes your projects, a 1.6 GB speech model and its Python setup next to itself.
4. **Double-click `start.command`.** If macOS blocks it, right-click it → Open → Open. The first start takes a few minutes while it installs. Then the editor opens at http://localhost:8790. Keep that Terminal window open while you work.
5. The first time you press **Auto-caption**, it downloads the speech model (about 1.6 GB, once).

Finished videos go to `~/Movies/Caption Studio/`. How to use the editor: `README.md`.

## Using it with Claude

- **Claude Code / Claude desktop (Code):** open this folder as the project. `CLAUDE.md` points Claude to the instructions.
- **As a skill, so any Claude Code session can use it:** copy the `skill/caption-studio` folder into `~/.claude/skills/`:
  `mkdir -p ~/.claude/skills && cp -R skill/caption-studio ~/.claude/skills/`
  Then tell Claude where this Caption Studio folder lives the first time you use it.

## What's included

- `index.html`: the editor. `server.py`: the local server and exporter. `transcribe.py`: on-device Whisper. `cutout.py` + `vision_cut.js`: captions behind people (macOS Vision).
- `kits.json`: two starter kits of fonts, colours and looks ("Mihir" and "Aparika"). Edit or replace them with **Edit** at the top of the editor.
- `fonts/`: the Aparika font used by the Aparika kit. Fonts you add with **+ font** go in `fonts/user/`.

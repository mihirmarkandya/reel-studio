# Reel Studio

**Just want to use it?** Download the `.dmg` from the [Releases page](../../releases) and follow [INSTALL.md](INSTALL.md) (Apple-chip Macs; one "Open Anyway" click the first time).

**Developers:** double-click `Open Reel Studio.command` (first time: `scripts/setup-dev.sh`, then `cd app && npm install`). Build the .dmg with `scripts/build-dmg.sh`. Licences: [LICENSES.md](LICENSES.md).

One project per reel: script → shots → voice → rough cut → stabilise → colour → captions → music → export (1080×1920).
Original footage is only ever read. Phase (a): a command, `./reel`. The app window comes in phase (b).

## Whose reel, and pasted scripts
- **Whose reel:** `--owner Mihir` or `--owner Aparika` (a choice in the app's New reel screen). Clips that show the other person, or both, are left out of shot picks and suggestions; strangers, hands and places stay. Leave it out to use every clip. Based on the `people` column of `Shot_Log.csv`.
- **Scripts:** paste a paragraph as it is. It is cut into shot-sized lines (sentences, then phrases of about 5 to 13 words). Lines you already wrote are kept; a `[line in brackets]` is a picture-only shot. `reel splitscript file.txt` previews the split.

## Make a reel

```
./reel make "Name" --script script.txt --footage /path/to/footage --picks picks.txt --voice voiceover.wav
```

- **script.txt**: one line per shot. A line in `[brackets]` is a picture-only shot (e.g. `[end: dusk from the car]` at the end gets 2 s after the voice).
- **Shots**: `--picks picks.txt` (your own: lines like `0868 @1.5`, add `stabilise` to steady a shot; or paste the Footage Browser's "Copy for Claude" text), or `--auto` (Claude picks from `Shot_Log.csv`; needs a Claude API key, about 20 cents a reel).
- **Voice**: `--voice file.wav` (a recording) or `--clone` (your own voice on this Mac; F5-TTS, non-commercial licence).
- It stops at captions: Caption Studio opens with the video ready and the script on your clipboard. Export from there, then `./reel export "<reel folder>"`.

## One step at a time

```
./reel status  "<reel folder>"
./reel shots   "<reel folder>" --set 6 --in 6.9      # change one shot (also --clip 0722, --stabilise)
./reel roughcut / stabilise / captions "<reel folder>"
./reel colour  "<reel folder>" --look warm           # natural, warm, cool, punchy, soft film
./reel music   "<reel folder>" song.mp3 --volume 0.25 --start 12
./reel export  "<reel folder>" [--no-captions]
```

## Folders

```
<reels folder>/In Progress/<date> <Name>/   project.json, script.txt, voice/, work/, captions/, music/
<reels folder>/Done/                         the reel folder moves here after export
<finished folder>/<Name>.mp4                 the final reel
```

The reel folder's Finder tag shows the last step done (e.g. "✓ Colour").
Settings (folders, voice sample) live in `~/Library/Application Support/Reel Studio/settings.json`, never in this repo.

## What needs Claude

Two things, both using your own key (add it in the app's Settings; it is kept in the Mac's Keychain):
- **Shot assistant** (tell it why a shot isn't working, it offers clips): about 8 cents for the first question, then about 2 cents each within 5 minutes, because the clip list is cached.
- **Let Claude pick all** / `--auto`: about 20 cents a reel.

Everything else runs on the Mac with no account.

## Caption Studio

`caption-studio/` is the shareable copy of Caption Studio, unchanged. The engine only uses its own settings
(`CAPTION_STUDIO_OUT`, `CAPTION_STUDIO_PORT`, `bin/ffmpeg`) and its `transcribe.py` to time the script lines.

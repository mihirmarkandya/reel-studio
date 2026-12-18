# Caption Studio

Drag-and-drop playful captions for Reels. Everything runs on this Mac.

**Start:** double-click `start.command`. It opens http://localhost:8790. Keep that Terminal window open while you work.

1. Drop a video in.
2. Add captions:
   - **🎙 Auto-caption**: Whisper listens to the audio on this Mac. Pick English, Hinglish (Roman letters) or Hindi, and how many words per caption (1 = one punchy word at a time). The first run downloads the speech model (1.6 GB) into `models/`.
   - **+ Caption** (or press N), **Paste script** (one line per caption, or chop the text every N words), or **Import SRT**.
3. Drag captions anywhere on the video. Handles: **corner** = size, **top dot** = rotate (hold ⇧ to snap), **yellow square** = curve (drag up for an arch, down for a smile).
4. **Playful mix ✦** gives every caption its own spot, tilt, curve, colour and entrance. Use **Re-roll look** on any you don't like, or ⌘Z.
5. Wrap a word in `*stars*` to make it the accent colour.
   - **Word by word:** under **Quick looks**, pick *Word by word* (each whole word pops in as you say it), *Word by word, no bounce* (it just appears) or *One word at a time* (only the word being spoken is on screen). **Use on all captions** gives every caption the same one.
   - **Fonts:** 80 fonts in groups; open **See every font** to see each one in its own style and click to use it. **+ font** adds your own, and it stays.
   - **Kits:** pick **Mihir** or **Aparika** at the top and the editor shows only that kit's fonts, colours and looks (**All** brings everything back). **Edit** chooses what is in each kit. To add from a caption, tap what to keep (Font, Colours, Spacing, Whole look), then **+ Mihir's kit** or **+ Aparika's kit**. Switching kits never changes captions you already made. Kits are saved in `kits.json`.
   - **Lines:** press Enter in the Text box to break the caption where you want (e.g. `quick breakfast` / `at` / `Savado` on three lines). Curved captions keep their lines too, each on its own arc.
   - **Place words anywhere:** under the video, set **Move** to **Each word** and drag any word on its own (arrow keys nudge it). Words not spoken yet show with a yellow outline so you can place them; in the video they still appear on cue. **Back in line** undoes the placement. **Whole line** moves the caption as one.
   - **Style the line or one word:** the switch at the top of the style panel is the same as **Move**. On **Whole line**, font, size, spacing, curve, rotate, colour, outline, shadow and background change the whole caption. On **Each word** they change only the word you clicked, and the panel names it. Words you placed by hand stay where they are. Line height, align, depth and motion always belong to the whole line.
   - **Colours:** click any colour box for the kit's colours, colours from the shot on screen, a full chart and lighter/darker steps, or **Pick from video** to take one from the footage. The HDR export matches the colour you picked.
   - **Depth (caption behind something):** select a caption, then **Depth → Put behind something…**. Choose **People** or **Main object** (cut out automatically with macOS Vision, click a piece to leave it out), or **Draw around it** for anything else: click around its edge and it is followed through the shot. Works in the editor and every export. Drawn outlines suit solid things that keep their shape. Cutouts are saved in `projects/cutouts/`; the work is done by `cutout.py` and `vision_cut.js`.
   - **One word:** click it on the video, or its chip under **Words**, to change its font, size, lift, tilt, colour and when it appears.
   - **One letter:** with a word picked, click a letter chip under **Letters** to change that letter's size, shift ↔, lift ↕, tilt and colour. On the video, ⌥-click a letter to pick it and ⌥-drag to move it.
6. Export:
   - **Export MP4**: your video with the captions burned in. Import it into Edits. iPhone HDR clips stay HDR.
   - **Overlay .mov (DaVinci)**: transparent ProRes 4444 with only the captions. Put it on V2 above the clip, at the same start frame.

Finished MP4s go to `~/Movies/Caption Studio/` (set `CAPTION_STUDIO_OUT` to change it) as `<video name>_captions.mp4` (a repeat export gets `-2`, `-3`; nothing is ever replaced). DaVinci overlays go to `exports/`. Every change saves itself to one project file per video in `projects/` (the top bar shows "✓ Saved · file name"; click it to see the file in Finder). Opening the same video again picks the project back up, so you can keep working on the same reel. You can rename the file (e.g. `rakkar.captions.json`) and it is still found. Older versions are kept in `projects/backups/` (one every 10 minutes, last 30).
Uses ffmpeg from Homebrew (`brew install ffmpeg`), or an ffmpeg placed in `bin/` inside this folder.

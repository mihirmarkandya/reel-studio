# Install Reel Studio (Mac with Apple chip, M1 or newer)

Reel Studio turns a script and a voice recording into a finished 1080×1920 reel.
It is free and it is not registered with Apple, so your Mac asks for one extra click the first time.

## 1. Put it in Applications
1. Download **Reel-Studio-…-AppleSilicon.dmg** from the Releases page.
2. Double-click it. Drag **Reel Studio** onto **Applications**.

## 2. Open it the first time ("Open Anyway")
1. Open **Reel Studio** from Applications (double-click). A message says it *"cannot be opened"* or *"could not verify it is free of malware"*. Click **Done** (not Move to Trash).
2. Open **System Settings → Privacy & Security** and scroll to the bottom.
3. You will see *"Reel Studio was blocked…"*. Click **Open Anyway**, then enter your Mac password.
4. Click **Open** in the next message. You only do this once.

If the app says it is "damaged": open **Terminal** once and run
`xattr -cr "/Applications/Reel Studio.app"` , then open it again.

## 3. First setup (2 minutes)
1. Click **Settings** (top right). Choose where reels in progress live and where finished reels go.
2. Optional: your **Claude API key** (console.anthropic.com → API Keys) for the Shot assistant. It is kept in your Mac's Keychain. Skip it and everything else still works.
3. **Label your footage once** (this makes shot picking work well): **New reel** → choose your footage folder → **Copy labelling prompt** → paste it into Claude (Claude Code, or the Claude app with access to that folder). Claude looks at your clips and writes a description for each into `Shot_Log.csv` in that folder. Your clips are never renamed or changed. Details: `labeller/README.md`.
4. **New reel** → name, footage folder, script (one line per shot; a `[line in brackets]` is a picture-only shot).
5. The first time you do **Voice**, the app downloads the speech model (about 1.6 GB, one time, needs internet).

## Good to know
- Your clips are never changed or copied. The app only reads them.
- The caption fonts other than Aparika's load from the internet.
- Without a `Shot_Log.csv`, the app only sees file names like `IMG_4821.MOV`, so label first.
- Intel Macs are not supported.
- Licences and the ffmpeg source link: see `LICENSES.md`.

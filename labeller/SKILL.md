---
name: label-my-footage
description: Label a folder of video clips so Reel Studio can match script lines to shots. Makes contact sheets, writes a one-sentence description and tags for every clip, and saves them to Shot_Log.csv in that folder. Use when someone says they want to label, catalogue or describe their footage before making a reel in Reel Studio.
---

I want to label my footage folder so Reel Studio can find the right clip for every line of a script. Please do it for me, step by step.

Footage folder: the folder the user names (use it wherever `<FOLDER>` appears below; if they haven't said, ask).
Reel Studio's labelling tool (run it in the Terminal / bash): "/Applications/Reel Studio.app/Contents/Resources/python/bin/python3" "/Applications/Reel Studio.app/Contents/Resources/engine/reel.py" label check|scan|merge

**Safety rules:** never rename, move, delete or edit my clips. The only things you may create are `Shot_Log.csv` and the `_labels` folder inside the footage folder. If a clip can't be read, skip it and tell me at the end.

**Steps**
1. Ask me **one** question first, in a single message: who usually appears on camera (names), and the trip or place names if I know them. If I say "skip", go on without.
2. Run `"/Applications/Reel Studio.app/Contents/Resources/python/bin/python3" "/Applications/Reel Studio.app/Contents/Resources/engine/reel.py" label check "<FOLDER>"`. It says how many clips still need a description.
3. Run `"/Applications/Reel Studio.app/Contents/Resources/python/bin/python3" "/Applications/Reel Studio.app/Contents/Resources/engine/reel.py" label scan "<FOLDER>" --limit 90`. It makes contact sheets (pictures) in `_labels/sheets` and lists them. One sheet holds 18 clips. Each tile is one clip: 3 frames (near the start, middle, near the end) with the clip's number and length in the top-left corner.
4. **Look at every sheet picture.** For each numbered clip write:
   - `description`: one plain sentence in English. Say what the shot shows and how it is framed (wide, close-up, POV…). If the clip changes, say what it opens on and what comes next, with rough seconds ("street with parked cars for about 3 s, then snowy peaks"). Add the mood or use when it is obvious ("calm, good as an ending"). Reel Studio matches script lines to clips by reading these sentences, so be specific, not generic.
   - `tags`: 2–5 words from this list, comma separated: drive, road, street, landscape, nature, water, architecture, interior, stay, cafe, food, drink, hands, art, craft, people, talking, pov, wide, close-up, detail, golden-hour, night, rainy, cozy, hook, transition, ending, establishing. Add a new tag only if none fits.
   - `people`: who is on camera, using the names I gave you, or `Hands`, `Others` (strangers), `None`. Add ", to confirm" when you are guessing. Never guess who a stranger is.
   - `place`: the place or trip name, if known.
5. Save your answers as a JSON list in `_labels/descriptions.json`, one object per clip, using the clip's number as `id`:
   `[{"id": 1, "place": "Shimla", "people": "None", "description": "…", "tags": "drive, road, wide"}, …]`
6. Run `"/Applications/Reel Studio.app/Contents/Resources/python/bin/python3" "/Applications/Reel Studio.app/Contents/Resources/engine/reel.py" label merge "<FOLDER>" "<FOLDER>/_labels/descriptions.json"`. It adds the rows to `Shot_Log.csv` and never overwrites descriptions that already exist.
7. Repeat steps 3–6 until `label check` says 0 still need a description.
8. Finish with a short report (5–8 lines): how many clips are labelled, a few standout clips that would make good hooks, and anything you were unsure about. Do not ask more questions after the first one.

When it is done, open Reel Studio → New reel, pick this folder, and it will show that the clips are described.

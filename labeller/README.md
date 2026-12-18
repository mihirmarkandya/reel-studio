# Labelling your footage for Reel Studio

Reel Studio picks shots by reading a short description of every clip (`Shot_Log.csv`, in your footage folder). Without it, it only sees file names like `IMG_4821.MOV`, so shot picking and the Shot assistant work poorly. Labelling is done once per folder, and again only for new clips.

**Easiest way:** in Reel Studio click **New reel → choose your footage folder → Copy labelling prompt**, then paste it into Claude (Claude Code, or the Claude app with access to your folder). Claude does the rest. It uses your Claude plan, not an API key, and your clips are never renamed or changed.

**As a skill** (Claude Code): copy `SKILL.md` into `~/.claude/skills/label-my-footage/`, then say "label my footage in <folder>".

How it works: `reel label scan` makes contact sheets (3 frames per clip, 18 clips per sheet); Claude looks at them and writes descriptions; `reel label merge` saves them to `Shot_Log.csv`. Re-running only handles clips without a description, keeps your stars and notes, and backs up the old log to `_labels/backup/`.

`PROMPT.md` is the master text (the app fills in the folder and the tool's path); `SKILL.md` is the same steps for Claude Code. Keep them in step when editing.

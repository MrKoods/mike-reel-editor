# Mike Reel Editor

Automated editing for Mike's reels: Nick films on a phone and drops the clips in a Google Drive folder;
one agent (Claude Code in VS Code) turns them into finished vertical reels, using nine skills (one per step),
free open-source tools and two human checkpoints.

```
Drive 1 Inbox ─► intake ─► log ─► select ─► [Nick: paper edit] ─► assemble ─► graphics ─► finish ─► qc ─► deliver ─► Drive 2 For Review ─► [Nick: watch]
                                                                                                               feedback ◄── Nick's notes
```

| # | Step | What happens | Who decides |
|---|---|---|---|
| 1 | intake | New clips in the Inbox become jobs; working copy (30 fps, HDR to standard colour); original to Raw Archive | code |
| 2 | log | Transcript with word times, speech segments, Mike's face position | code |
| 3 | select | Which script(s) a clip holds, best take of each line, pauses to keep -> **paper edit** | agent, then **Nick** |
| 4 | assemble | Rough cut: cuts, swipes, colour, cleaned voice | code |
| 5 | graphics | Hook label and pop-up chips (plan.json) | agent |
| 6 | finish | Captions, graphics, music, sound effects, -14 LUFS, final render | code |
| 7 | qc | Post caption, machine checks (compliance, loudness, size, black frames), contact sheet | agent + code |
| 8 | deliver | Reel + caption to Drive "2 For Review", tracker update | code |
| 9 | feedback | Nick's notes -> fixes now, rules for next time | agent |

The agent's instructions: `CLAUDE.md` (order and rules) and `.claude/skills/<step>/SKILL.md`.

## Tools (all free, run locally, no API keys)
| Job | Tool |
|---|---|
| Cutting, sound, checks, export | FFmpeg |
| Transcript with word times | NVIDIA Parakeet TDT 0.6B v2 via sherpa-onnx |
| Face position, movement | OpenCV |
| Captions and graphics | HyperFrames (HTML rendered to video, Apache 2.0) |
| Voice cleanup | FFmpeg denoiser; DeepFilterNet optional |
| Glue | Python 3.10+, Node.js 22+ |

## Set up (once, on Nick's PC)
1. Install: Python 3.10+, Node.js 22+, Git, and FFmpeg (Windows: `winget install Gyan.FFmpeg`, the full build).
2. Google Drive for Desktop, with the `Mike Reels` folder synced.
3. In this repo:
   ```
   python -m pip install -r requirements.txt
   python -m reel setup --drive "G:\My Drive\Mike Sale Cycle\Mike Reels"
   python -m reel doctor
   ```
   Setup downloads the speech and face models (about 650 MB) into `models/`, writes `studio.json`, and
   creates the Drive folders (2 For Review, 3 Approved, 4 Posted, Raw Archive, Assets).

## Use
Open the repo in VS Code, start Claude Code, and say **"edit the inbox"**. It runs intake, log and select
for every new clip and stops with a paper edit for you. Approve it, and it carries on to delivery.
`python -m reel status` shows where every clip is.

## Dashboard (no terminal needed)
Double-click **Mike Reel Dashboard** on the Desktop (or `Mike Reel Dashboard.cmd` in this folder). It opens
<http://127.0.0.1:8765> in the browser; leave its black window open while you use it, close it to stop.
To put the shortcut on the Desktop again: `python -m reel dashboard --install-shortcut`.

- **Board**: every reel as a card in the column of the step it's at (1 Intake ... 9 Feedback), takes of the same
  script grouped together (star the one you prefer), with its status (ready to run, waiting for you, needs Claude,
  HOLD, failed), compliance flags, LOOK AT notes and steps that are out of date. Top bar: new clips in
  "1 Inbox", what's waiting for you, `reel doctor`, and a done / now / next checklist for the batch.
- **Reel page** (click a card): working copy, rough cut and final render side by side with the transcript (click a
  word to jump; the word being spoken lights up), the LOOK AT lines (click to hear each one), compliance flags with
  their times, the paper edit, the script next to what Mike said, QC results, contact sheet and post caption.
- **Your review**: Keep / Cut / Not sure for each LOOK AT line (`reels/<id>/decisions.json`), notes
  (`reels/<id>/nick-notes.md`), Approve paper edit, Mark as preferred take. These only save files; Claude applies
  them at the start of its next session.
- **Steps**: buttons run log, select, approve, assemble, finish, qc and deliver (each asks first; deliver asks you
  to type the reel id) with live output, one at a time per clip. A compliance HOLD disables finish, qc and deliver
  and says why. Steps that need judgment (choosing takes, the graphics plan, the caption) show "needs Claude" with
  a line to copy into Claude Code.

It only reads the job files, serves videos to your own PC (localhost), and never edits Raw Archive or posts anything.

## Files
`reel/` code (`reel/dashboard.py` + `reel/dashboard_static/` the dashboard) · `.claude/skills/` the nine skills · `CLAUDE.md` the harness · `brand/styles/` looks ·
`assets/` CC0 music and sound effects (`ASSETS.md`) · `rules/compliance.json` banned words (if the email
engine gets its own copy later, keep both in sync) · `rules/editing-rules.md` rules learned from reviews ·
`library/scripts.json` scripts to match against · `examples/` approved graphics plan.
Not in git: `models/`, `jobs/`, `studio.json`.

## Tests
`python -m pytest -q`

History: started as the `reel-factory` folder in MrKoods/mike-lead-engine (phase 1, commit 7377b8f,
19 Dec 2026); moved here on 22 Dec 2026.

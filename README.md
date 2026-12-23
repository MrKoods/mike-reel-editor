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

## Folders on Nick's PC
```
Documents\Mike Reels Studio\        the work (not in git) - everything you open
  Open Dashboard.cmd                 starts the dashboard (Desktop shortcut "Mike Reels Dashboard" points here)
  START HERE.txt                     the workflow and this map, in plain words
  Clips\2026-12-21_IMG_2790\         one folder per raw clip: working copy, transcript, paper edit
    reels\1.3B\                      one folder per reel: rough cut, final render, caption, QC,
                                     nick-notes.md + decisions.json (written by the dashboard)
  preferred-takes.json, tracker-updates.csv
Documents\Git\mike-reel-editor\    this repo: the code (GitHub). Open it in VS Code to talk to Claude Code.
G:\My Drive\...\Mike Reels\         the hand-offs: 1 Inbox -> 2 For Review -> 3 Approved -> 4 Posted, Raw Archive
```
`python -m reel setup --studio-only [--studio DIR]` makes the studio folder (moving an old `jobs/` into it),
writes the launcher and START HERE.txt, puts the shortcut on the Desktop, and lets Claude Code work there.

## Dashboard (no terminal needed)
Double-click **Mike Reels Dashboard** on the Desktop. It opens <http://127.0.0.1:8765> in the browser; leave its
black window open while you use it, close it to stop.

- **Home**: "Your next step" (what to do and a button to start), then three to-do lists: **You** (your checkpoints,
  HOLDs, failures, deliveries, each with how to do it), **Claude** (the prompts to paste into Claude Code, all in one
  copy) and **Buttons ready** (code steps waiting for a press). Below: where the batch is in the 9 steps
  (done / now / next), and the **workflow board**: the 9 steps plus your three checkpoints (approve paper edit,
  review rough cut, watch in For Review) left to right, empty stages folded, takes of one script grouped with a
  star for the one you prefer. **How it works** explains every stage, the folders and the words used.
- **Reel page** (click a card): where the reel is on the workflow path, a **What to do now** box (the steps for
  this stage with progress, the one button or prompt that moves it on), previous / next reel in the same stage,
  then the videos (working copy, rough cut, final) with a clickable transcript (the word being spoken lights up),
  LOOK AT lines (click to hear each), compliance flags with times, paper edit, script vs what Mike said, QC,
  contact sheet, caption, and Files (with Open folder buttons).
- **Your review** only saves files: Keep / Cut / Not sure per LOOK AT line (`decisions.json`), notes
  (`nick-notes.md`), Approve paper edit, preferred take. Claude applies them.
- **Move cards between columns**: drag a card to any stage on the board, backwards or forwards, to organise it.
  It's display only (saved in `board-positions.json` in the studio folder): no step runs or is undone, the to-do
  lists and buttons follow the real stage (shown on the card, with ↺ to put it back), and when the automation moves
  the reel on, the card follows it again.
- **Drag videos out**: drag a card off the board (its newest video: final, else rough cut, else working copy), or a
  version button / the handle under the player on a reel page, onto the desktop, a folder or an upload window.
- **All steps**: run or re-run log, select, approve, assemble, finish, qc, deliver, with live output, one at a time
  per clip; each asks first, deliver asks you to type the reel id, a compliance HOLD locks finish/qc/deliver.

It only reads the job files, shows videos to your own PC (localhost), and never edits Raw Archive or posts anything.

## Files
`reel/` code (`reel/dashboard.py` + `reel/dashboard_static/` the dashboard) · `.claude/skills/` the nine skills · `CLAUDE.md` the harness · `brand/styles/` looks ·
`assets/` CC0 music and sound effects (`ASSETS.md`) · `rules/compliance.json` banned words (if the email
engine gets its own copy later, keep both in sync) · `rules/editing-rules.md` rules learned from reviews ·
`library/scripts.json` scripts to match against · `examples/` approved graphics plan.
Not in git: `models/`, `studio.json`, and the studio folder (outside the repo).

## Tests
`python -m pytest -q`

History: started as the `reel-factory` folder in MrKoods/mike-lead-engine (phase 1, commit 7377b8f,
19 Dec 2026); moved here on 22 Dec 2026.

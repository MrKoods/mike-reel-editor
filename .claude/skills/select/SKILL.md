---
name: select
description: Step 3 of Mike's reel editing. Decide which script each clip is and which takes to keep, then write edl.json and the paper edit for Nick.
---
# Select (the hardest step: be careful and honest)

You are a picture editor choosing takes. Inputs: `Clips/JOB/segments.md`, `library/scripts.json`,
`rules/editing-rules.md`, and the Reel Tracker's notes if Nick gives them.

## 1. Which script(s) is this clip?
Compare the segments to the `exact` text of each script in the library. A clip can hold one reel, several
reels, or retakes of one. If nothing matches, first refresh the library from the tracker (see `library/README.md`); if it
still doesn't match, stop and ask Nick which script it is.

## 2. Pick the takes, line by line
Go through the script in order. For each line, find every segment (or part of one) where Mike says it.
- Prefer the **last complete** take unless an earlier one is clearly cleaner.
- Drop: false starts, "let me do that again", stumbles, talk to the person filming, laughs between takes.
- Trim inside a segment with `from` / `to` (word numbers from segments.md) when a take starts with a
  restart or ends with a stumble.
- **Scripted pauses**: read the script's `direction`. "Pause after...", "Leave a beat...", "keep the long
  stare" mean: keep those two segments joined (`"join": true`) so the real pause plays. `join` only works
  on the very next segment in the clip, kept from its start.
- Never reorder lines away from the script, never keep words that aren't in the script unless they're
  clearly better and add nothing risky (say so in notes).

## 3. Write `Clips/JOB/edl.json`
```json
{
  "reels": [
    {"id": "1.1A", "segments": [{"seg": 4}, {"seg": 5, "join": true}, {"seg": 9, "from": 2}, {"seg": 12, "to": 15}],
     "notes": "Line 3: second take, first had a stumble on 'groceries'. Kept the pause after line 1 (direction)."}
  ],
  "unused": [{"seg": 1, "why": "false start"}, {"seg": 2, "why": "first take of line 1, re-done in 4"}]
}
```
Every segment must appear in a reel or in `unused` with a reason.

## 4. Build the paper edit
`python -m reel select JOB`. It writes `paper-edit.md` (what you kept, line by line) and scores each reel
against its script (% of script words kept). Below 85% it says **CHECK**: look again before showing Nick.
Fix the edl and re-run until it's right or you can explain the gap (e.g. Mike improvised a better line).

## 5. Stop for Nick
Show Nick the paper edit (path + a short summary per reel: takes chosen, anything you weren't sure about).
When he approves: `python -m reel approve JOB`. If he asks for changes, edit edl.json and re-run select.
Early batches always stop here. Once Nick says select is reliable, he may tell you to skip this stop.

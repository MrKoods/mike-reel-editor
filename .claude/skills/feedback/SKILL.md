---
name: feedback
description: Step 9 of Mike's reel editing. Turn Nick's review notes on a reel into fixes now and rules for next time.
---
# Feedback

When Nick reviews a reel and gives notes ("captions covered his face", "cut the pause in the skit", "music too loud"):

1. **Fix this reel.** Work out which step caused it and redo from there:
   - wrong take / bad cut / lost pause -> edit `edl.json`, `select`, `assemble`, `finish`
   - chips, hook, timing of graphics -> edit `plan.json`, `finish`
   - music, loudness, colour, caption size or position -> a style setting in `brand/styles/<style>.json`
     (make a copy rather than changing the approved `editor` look, unless Nick says the change is for good)
   - post caption -> `caption.txt`, `qc`
   Then `qc` and `deliver` again.
2. **Make it a rule.** If the note would apply to other reels, add one line to `rules/editing-rules.md` under
   "From Nick's reviews", in plain words, with the date and reel: `- Keep music under the voice in skits. (1.3D, 23 Dec)`.
   One-off notes about this reel only don't become rules.
3. **Code changes** (cut timing, caption layout) only when a style setting can't do it, and only after telling
   Nick what you'll change. Run `python -m pytest -q` after.
4. Log it: `python -m reel status` and tell Nick what changed and what's now a rule.

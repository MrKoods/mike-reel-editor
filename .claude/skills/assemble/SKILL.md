---
name: assemble
description: Step 4 of Mike's reel editing. Make the rough cut from the approved paper edit (cuts, transitions, colour, cleaned voice; no graphics).
---
# Assemble

1. `python -m reel assemble JOB` (all reels in the job) or `--reel 1.1A`. Fast: a minute or two.
2. Output: `Clips/JOB/reels/<id>/<id> - rough cut.mp4`, with the approved cuts, swipe transitions, the
   style's colour grade and cleaned voice (ffmpeg denoiser, or DeepFilterNet if studio.json turns it on).
3. Check before going on (watch it, or at least scrub the cut points):
   - Each shot starts on Mike's first word; no dead air after a swipe.
   - Joined pauses play as the script intends.
   - No half-words at a cut. If a cut clips a word, adjust `from`/`to` in edl.json, run select, then assemble again.
How cuts are placed (from the approved Dec 2026 reel): a pause of 0.7 s+ is a cut; each shot starts 0.08 s
before speech, holds about 0.45 s after the last word, and always stops 0.15 s before Mike reaches for the phone.

Next: the `graphics` skill.

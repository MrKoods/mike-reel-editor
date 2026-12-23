---
name: finish
description: Step 6 of Mike's reel editing. Final render - captions, graphics, music, sound effects, loudness.
---
# Finish

1. `python -m reel finish JOB --reel <id>` (uses `reels/<id>/plan.json` and studio.json's default style;
   `--style clean` or `raw` for the other looks). The graphics render is the slow part (several minutes).
2. Output: `Clips/JOB/reels/<id>/<id> - editor.mp4` and `report_editor.json`.
3. Sound (done here): voice cleanup, music ducking under the voice at the style's level, whooshes on swipes,
   pops on chips, then -14 LUFS for Reels/Shorts.
4. Read what it prints:
   - **FLAG** = a compliance word in what he says or on screen. Stop for this reel and tell Nick. Don't
     reword chips to hide it; if the flag is in a chip you wrote, fix the chip and run finish again.
   - Warnings (skipped anchors, HyperFrames check) = fix plan.json and re-run, or note it for Nick.
5. If HyperFrames fails, run `npx --yes hyperframes@0.10.43 check` inside `reels/<id>/hf_editor/` to see why.

Next: the `qc` skill.

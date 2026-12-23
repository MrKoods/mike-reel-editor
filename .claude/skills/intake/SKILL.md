---
name: intake
description: Step 1 of Mike's reel editing. Use when new raw clips are in the Drive Inbox, or Nick says "edit the inbox".
---
# Intake

1. `python -m reel intake`
   - Each new video in `Mike Reels/1 Inbox` becomes `Clips/<date>_<clip name>/` in the studio folder with a working copy
     (`work.mp4`: 30 fps, standard colour, 48 kHz audio).
   - The original moves to `Mike Reels/Raw Archive`. Use `--keep` to leave originals in the Inbox (testing).
2. Read the notes it prints. "HDR clip ... no zscale" means colours may look washed out: tell Nick the fix
   (full ffmpeg build) but carry on.
3. A clip that fails is reported and skipped; the rest still run.

Don't: rename, re-encode or open the originals yourself. If Drive for Desktop hasn't finished syncing a clip
(file is tiny or won't open), wait and retry rather than ingesting a partial file.

Next: the `log` skill for each new job.

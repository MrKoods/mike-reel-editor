---
name: log
description: Step 2 of Mike's reel editing. Transcribe a clip and split it into segments, before choosing takes.
---
# Log

1. `python -m reel log JOB` (JOB = job folder or clip name, e.g. IMG_2786). Takes a few minutes per clip.
2. It writes, in the job folder:
   - `segments.md`: every stretch of talking between pauses of 0.7 s or more, with word numbers `[k]`.
     **This is what you read in select.**
   - `segments.json`, `words_source.json`, `transcript.txt`, `shots.json`, `layout.json`.
3. Check the output:
   - Spoken compliance flags: note them; they'll matter in select (avoid flagged takes if there's a clean one).
   - Layout notes (face too low, etc.): tell Nick, since it affects where graphics can go.
   - Transcript quality: the speech model mishears some words (names, "401(k)"). That's fine; judge takes by
     sound and sense, not exact spelling.

Next: the `select` skill.

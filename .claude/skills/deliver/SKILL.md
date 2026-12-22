---
name: deliver
description: Step 8 of Mike's reel editing. Send a passed reel to Drive "2 For Review" and record the tracker change.
---
# Deliver

1. `python -m reel deliver JOB --reel <id>`. Only works after qc PASS (`--force` only if Nick says so).
2. It copies the reel, `caption.txt`, the contact sheet and a `qc.txt` summary to
   `Mike Reels/2 For Review/<id> - <title>/`, and adds a row to `jobs/tracker-updates.csv` (status Edited).
3. Tracker: if you have a Google Sheets tool, set that reel's Status to **Edited** in the Reels tab of the
   Reel Tracker and add the Drive folder to its Notes; then mark the csv row applied. If you don't, tell Nick
   the rows in `jobs/tracker-updates.csv` so he (or the Claude app) can apply them.
4. Tell Nick: which reels are in For Review, anything you weren't sure about, and how long each is.

After Nick approves, he moves the folder to `3 Approved`; Mike posts from there. You never post.

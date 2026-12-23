---
name: deliver
description: Step 8 of Mike's reel editing. Send a passed reel to Drive "2 For Review" and record the tracker change.
---
# Deliver

1. `python -m reel deliver JOB --reel <id>`. Only works after qc PASS (`--force` only if Nick says so).
2. It copies the reel, `caption.txt`, the contact sheet and a `qc.txt` summary to
   `Mike Reels/2 For Review/<id> - <title>/`, and adds a row to `tracker-updates.csv` (studio folder) (status Edited).
3. Tracker: with your Google Sheets tool, set that reel's Status to **Edited** in the Reels tab of the Reel
   Tracker (column H, row where column A is the reel id) and add "In 2 For Review <date>" to its Notes
   (column J, keep what's there). Then change the row's `applied` to `yes` in `tracker-updates.csv` (studio folder).
   If the Sheets tool fails, leave the row as `no` and tell Nick.
4. Tell Nick: which reels are in For Review, anything you weren't sure about, and how long each is.

After Nick approves, he moves the folder to `3 Approved`; Mike posts from there. You never post.

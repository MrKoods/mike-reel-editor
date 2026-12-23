---
name: qc
description: Step 7 of Mike's reel editing. Write the post caption, then run the machine checks on a finished reel.
---
# QC

## 1. Write the post caption: `Clips/JOB/reels/<id>/caption.txt`
1. First line under 12 words: the hook as a question or short claim Mike makes in the video. Nothing he
   doesn't say.
2. Two or three short lines with one useful point from the video, in plain words.
3. Ending: the video's own last line, or "More in the link in my bio." **No "comment a word" endings**
   (dropped 17 Dec 2026) unless Nick says this reel has one and the freebie is ready.
4. One line: "Educational only, not advice for your situation."
5. 3 to 5 hashtags: topic tags (#lifeinsurance only on life insurance topics, #retirement, #annuities,
   #familyfinances ...). No brand or company tags.
Under 600 characters, compliance rules apply, no money emojis.

## 2. Run the checks
`python -m reel qc JOB --reel <id>` -> PASS or HOLD, plus `<id> - contact sheet.jpg` (10 stills).
- HOLD (fix before delivering): compliance in speech, chips or caption; wrong frame size; loudness off by
  more than 2 LU; black frames.
- Warnings: length outside 15-90 s; silences over 1.2 s (fine if the script asks for the pause).
Look at the contact sheet yourself: face cut off? captions over his mouth? a chip covering something?

A HOLD you can fix (your chip, your caption): fix and re-run. A HOLD in Mike's words: stop and tell Nick.

Next: the `deliver` skill.

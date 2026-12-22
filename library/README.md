# Script library

`scripts.json` holds the word-for-word scripts the **select** step matches clips against. It is a copy of
the Scripts tab of the Mike Reel Tracker (Google Sheet), so the agent can work offline.

Right now it holds the 6 scripts filmed in batch 1 (20 Dec 2026): 1.1A, 1.3B, 1.4A, 2.2A, 2.4C, 4.1A.

**Before each new batch:** the agent copies the newly filmed scripts from the Scripts tab of the Reel Tracker
with its Google Sheets tool (reels with Status "Filmed" on the Reels tab that aren't here yet).
Each entry: `id`, `topic`, `worry`, `version`, `exact` (one line per sentence), `on_screen`, `direction`.
If a clip's script isn't here, select still works but can't score how well the cut matches the script.

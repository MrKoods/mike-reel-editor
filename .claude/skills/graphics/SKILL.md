---
name: graphics
description: Step 5 of Mike's reel editing. Plan the hook label and pop-up chips for one reel (plan.json).
---
# Graphics plan

Inputs: the reel's words with their times (`Clips/JOB/reels/<id>/words.txt`, written by assemble), the
script's `on_screen` and `direction` in `library/scripts.json`, `rules/compliance.json`,
`rules/editing-rules.md`, and `examples/work-coverage.plan.json` (the approved model answer).
Write `Clips/JOB/reels/<id>/plan.json`. Skip it for the `clean` and `raw` styles (no pop-ups).

## What to write
- `hook`: `{"text": "...", "until": {"t": 4.3}}`. 3 to 5 words naming the topic over the first sentence.
  A label, not a claim ("WHO GETS YOUR 401(K)?", not "YOUR FAMILY GETS NOTHING").
- `pops`: 5 to 8 groups, one per idea. Each: `start`, `end` anchors, and 1 to 4 `chips`
  `{"at": anchor, "text": "...", "icon": "...", "style": "..."}`; optional `"layout": "row"` and
  `"dim": {"at": anchor, "chips": [0, 1]}`.
- `hits`: 0 to 2 anchors for a low hit sound on the heaviest word.
- Start from the script's `on_screen` lines: they're what Nick approved. Everyday-scene versions keep an
  "Example" chip on screen.

Anchors: `{"word": "quit", "nth": 1, "offset": -0.05}` = start of the 1st word beginning with "quit", minus
0.05 s, counted through the reel's own words. `{"t": 1.9}` only in the first two seconds.
Icons: x, check, house, cash, chain, or none. Styles: none (white), gold (question/key phrase), dark (list),
strike (myth / what you lose), shrink ("smaller than you think").

## Rules
- Chip text is 1 to 4 words taken from what Mike says. Never add a fact he didn't say.
- Compliance applies to every chip: no prices, rates, percentages, dollar amounts, product or company names,
  "guaranteed", promises. Hedge as he does ("usually" stays "usually").
- Leave silent stretches and the last 2 seconds bare, except one closing chip on the ask.
- A chip on a word that isn't in the reel is skipped with a warning: check anchors against the words.
Return only valid JSON in the file.

Next: the `finish` skill.

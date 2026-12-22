"""Compliance check on everything a viewer will read or hear: transcript, on-screen text, caption.

Rules live in rules/compliance.json at the repo root, shared with the email engine.
Findings are flags for Mike, not auto-fixes: a reel with a flag is held, never silently changed.
"""
import json
import re
from pathlib import Path

from .config import RULES


def load_rules(path=RULES):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def check(texts: dict, rules=None):
    """texts: {"spoken": str, "on_screen": str, "caption": str}. Returns [{where, text, why}]."""
    rules = rules or load_rules()
    found = []
    for where, text in texts.items():
        if not text:
            continue
        low = text.lower()
        for b in rules["banned_phrases"]:
            pat = r"\b" + re.escape(b["text"]) + r"\b" if b.get("whole_word") else re.escape(b["text"])
            if re.search(pat, low):
                found.append({"where": where, "text": b["text"], "why": b["why"]})
        for name in rules["product_names"]:
            if name.lower() in low:
                found.append({"where": where, "text": name, "why": "Product names are not used in content"})
        for p in rules["patterns"]:
            m = re.search(p["regex"], text, re.I)
            if m:
                found.append({"where": where, "text": m.group(0), "why": p["why"]})
    allt = " ".join(t.lower() for t in texts.values() if t)
    for cue in rules.get("promise_cues", []):
        if all(re.search(r"\b" + re.escape(w), allt) for w in cue["all"]):
            found.append({"where": "all", "text": " + ".join(cue["all"]), "why": cue["why"]})
    return found


def plan_text(plan):
    parts = []
    if plan.get("hook"):
        parts.append(plan["hook"]["text"])
    for p in plan.get("pops", []):
        parts += [c["text"] for c in p["chips"]]
    return " | ".join(parts)

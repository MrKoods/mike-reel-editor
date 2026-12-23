"""Nick's dashboard: a local web page to see and manage every reel without typing commands.

  python -m reel dashboard                      serve on http://127.0.0.1:8765 and open the browser
  python -m reel dashboard --install-shortcut   put "Mike Reel Dashboard.cmd" on the Desktop

An organiser and viewer, not an editor. It reads the studio folder's Clips/*/job.json and the files beside
them, and writes only:
  Clips/<job>/reels/<id>/nick-notes.md    Nick's notes on a reel
  Clips/<job>/reels/<id>/decisions.json   Keep / Cut / Not sure for each LOOK AT line (the agent applies them)
  preferred-takes.json                    which take of a script Nick prefers (studio folder)
  board-positions.json                    where Nick dragged cards on the board (studio folder; display only)
  Clips/<job>/dashboard-runs.json         the last commands run from here, with their output
and runs the normal reel steps (python -m reel log/select/approve/assemble/finish/qc/deliver/intake), one
at a time per job. It never changes Mike's words, never touches Raw Archive, never posts anything.
Python standard library only.
"""
import hashlib
import json
import os
import shutil
import re
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from . import studio
from .config import LIBRARY, ROOT, SETTINGS
from .studio import CLIP_STEPS, REEL_STEPS, Job, load_json, save_json

PORT = 8765
STATIC = Path(__file__).resolve().parent / "dashboard_static"
STEPS = CLIP_STEPS + REEL_STEPS + ["feedback"]
STEP_LABELS = {"intake": "Intake", "log": "Log", "select": "Select", "assemble": "Assemble",
               "graphics": "Graphics", "finish": "Finish", "qc": "QC", "deliver": "Deliver",
               "feedback": "Feedback"}
JOB_COMMANDS = {"log", "select", "approve"}            # whole clip
REEL_COMMANDS = {"assemble", "finish", "qc", "deliver"}  # one reel
BLOCKED_BY_HOLD = {"finish", "qc", "deliver"}
DECISIONS = ("keep", "cut", "unsure")
MEDIA_TYPES = {".mp4": "video/mp4", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
TOL = 1.0  # seconds of slack when comparing step times and file times


def jobs_root():
    return Path(studio.JOBS)


def studio_root():
    return Path(studio.STUDIO)


# The workflow, left to right: the 9 steps plus Nick's three checkpoints. Used by the board, the guide page
# and START HERE.txt, so they always say the same thing.
WORKFLOW = [
    {"lane": "intake", "n": "1", "name": "Intake", "who": "code",
     "does": "New clips in Drive \"1 Inbox\" become clip folders with a working copy; the original goes to Raw Archive.",
     "you": "Drop the clips in Drive \"1 Inbox\". Press Run intake (Inbox button, top bar), or tell Claude \"edit the inbox\"."},
    {"lane": "log", "n": "2", "name": "Log", "who": "code",
     "does": "Transcript with word times, split into segments; finds Mike's face.",
     "you": "Press Run log (a few minutes per clip)."},
    {"lane": "select", "n": "3", "name": "Select", "who": "claude",
     "does": "Claude matches the clip to a script, picks the takes and writes the paper edit.",
     "you": "Copy the prompt into Claude Code."},
    {"lane": "approve", "n": "\u270b", "name": "Approve paper edit", "who": "you",
     "does": "You check which takes and lines Claude kept.",
     "you": "Read the Paper edit tab (and play the working copy if you like). Fine: press Approve paper edit. "
            "Not fine: write what to change in My notes and copy the prompt for Claude."},
    {"lane": "assemble", "n": "4", "name": "Assemble", "who": "code",
     "does": "Rough cut: cuts, swipes, colour, cleaned voice. No graphics yet.",
     "you": "Press Run assemble (a minute or two)."},
    {"lane": "review", "n": "\u270b", "name": "Review rough cut", "who": "you",
     "does": "You watch the rough cut and decide every LOOK AT line Claude flagged.",
     "you": "Play the rough cut. Click each LOOK AT line to hear it and choose Keep, Cut or Not sure. "
            "Add notes if anything else bugs you. Then copy the prompt for Claude."},
    {"lane": "graphics", "n": "5", "name": "Graphics", "who": "claude",
     "does": "Claude plans the hook label and pop-up chips (plan.json).",
     "you": "Copy the prompt into Claude Code."},
    {"lane": "finish", "n": "6", "name": "Finish", "who": "code",
     "does": "Final render: captions, graphics, music, sound effects, loudness.",
     "you": "Press Run finish (several minutes). It's blocked while there's a compliance HOLD."},
    {"lane": "qc", "n": "7", "name": "QC", "who": "claude",
     "does": "Claude writes the post caption; then the checks look at compliance, loudness, size and black frames.",
     "you": "Copy the prompt for the caption, then press Run qc."},
    {"lane": "deliver", "n": "8", "name": "Deliver", "who": "you",
     "does": "The reel, caption and contact sheet go to Drive \"2 For Review\".",
     "you": "Press Deliver and type the reel id to confirm."},
    {"lane": "watch", "n": "\u270b", "name": "Watch in For Review", "who": "you",
     "does": "You watch the finished reel in Drive \"2 For Review\".",
     "you": "Open its folder and watch it. Happy: move the folder to \"3 Approved\" (Mike posts from there). "
            "Not happy: write notes here and copy the prompt for Claude."},
    {"lane": "feedback", "n": "9", "name": "Feedback", "who": "claude",
     "does": "Claude fixes the reel from your notes and turns them into rules for next time.",
     "you": "Copy the prompt into Claude Code."},
]
WHO = {"code": "Button", "claude": "Claude", "you": "You"}
GLOSSARY = [
    ("Paper edit", "The list of takes and lines Claude kept from a clip, before anything is cut. You approve it."),
    ("LOOK AT line", "A line Claude kept but wants you to judge: risky words, a recommendation, talk to the person "
                     "filming. You choose Keep, Cut or Not sure."),
    ("HOLD", "A compliance stop: a banned word or claim (rules/compliance.json) is in what Mike says, on screen or "
             "in the caption. Finish, qc and deliver stay locked until the line is cut or Nick decides."),
    ("Out of date", "A step that ran before something it depends on changed. Run it again."),
    ("Take", "One recording of a script. Several takes of one script are grouped; star the one you prefer."),
]

# =====================================================================================
# readers
# =====================================================================================

def ts(at):
    """job.json 'at' ("2026-12-22 13:15:21", local time) -> epoch seconds, or None."""
    if not at:
        return None
    try:
        return time.mktime(time.strptime(at, "%Y-%m-%d %H:%M:%S"))
    except (ValueError, TypeError):
        return None


def mtime(p):
    p = Path(p)
    return p.stat().st_mtime if p.exists() else None


def newer(a, b):
    """True when time a is clearly after time b (both may be None)."""
    return a is not None and b is not None and a > b + TOL


def read_text(p):
    p = Path(p)
    return p.read_text(encoding="utf-8") if p.exists() else ""


def library():
    return {s["id"].lower(): s for s in (load_json(LIBRARY, []) or [])}


def clip_name(job):
    return Path(job.data.get("source", {}).get("name", job.name)).stem


# ---------- words and phrases ----------

def norm(text):
    return re.findall(r"[a-z0-9']+", (text or "").lower().replace("\u2019", "'"))


def _find_seq(toks, seq, start=0):
    """First place seq (or the longest prefix of it, at least 3 tokens) occurs in toks at or after start."""
    if not seq:
        return None
    for n in range(len(seq), min(len(seq), 3) - 1, -1):
        sub = seq[:n]
        for i in range(start, len(toks) - n + 1):
            if toks[i:i + n] == sub:
                return i, n
    return None


def find_phrase(words, quote_text):
    """Where a quoted line sits in a word list ([{text, start, end}, ...]).

    "..." in the quote skips words. Returns {"first", "last", "partial"} (word indexes) or None.
    partial = the quote wasn't matched to its end, or it trails off with "...": the exact cut needs a look.
    """
    parts = [p for p in re.split(r"\.\.\.|\u2026", quote_text or "") if norm(p)]
    if not parts:
        return None
    flat = [(tok, i) for i, w in enumerate(words) for tok in norm(w.get("text", ""))]
    toks = [t for t, _ in flat]
    first = norm(parts[0])
    hit = _find_seq(toks, first)
    if not hit:
        return None
    i, n = hit
    end = i + n - 1
    exact = n == len(first)
    if len(parts) > 1:
        last = norm(parts[-1])
        hit2 = _find_seq(toks, last, end + 1)
        if hit2 and hit2[0] - end < 80:
            end = hit2[0] + hit2[1] - 1
            exact = exact and hit2[1] == len(last)
        else:
            exact = False
    partial = not exact or quote_text.rstrip().endswith(("...", "\u2026"))
    return {"first": flat[i][1], "last": flat[end][1], "partial": partial}


def phrase_times(words, quote_text):
    hit = find_phrase(words, quote_text)
    if not hit:
        return None
    return {"start": words[hit["first"]]["start"], "end": words[hit["last"]]["end"], "partial": hit["partial"]}


# ---------- LOOK AT notes ----------

def _split_top(text, sep=";"):
    """Split on sep outside "quotes" and (brackets)."""
    out, cur, depth, inq = [], "", 0, False
    for ch in text:
        if ch == '"':
            inq = not inq
        elif not inq and ch == "(":
            depth += 1
        elif not inq and ch == ")":
            depth = max(0, depth - 1)
        if ch == sep and depth == 0 and not inq:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [s.strip() for s in out if s.strip()]


def _top_quotes(item):
    """Quoted text outside (brackets): the lines Mike says, not the reasons given about them."""
    out, cur, depth, inq = [], "", 0, False
    for ch in item:
        if ch == '"':
            if inq and depth == 0 and cur.strip():
                out.append(cur.strip())
            inq, cur = not inq, ""
        elif inq:
            cur += ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
    return out


def look_at_items(notes):
    """The "LOOK AT:" part of an edl.json reel note, one entry per ;-separated item."""
    notes = (notes or "").replace("\u201c", '"').replace("\u201d", '"')
    m = re.search(r"LOOK AT\s*:?", notes)
    if not m:
        return []
    rest = notes[m.end():]
    # the list ends at the first full stop outside quotes and brackets ("... recommendation. Without it ...")
    depth, inq = 0, False
    for i, ch in enumerate(rest):
        if ch == '"':
            inq = not inq
        elif not inq and ch == "(":
            depth += 1
        elif not inq and ch == ")":
            depth = max(0, depth - 1)
        elif ch == "." and not inq and depth == 0 and re.match(r"\.\s+[A-Z]", rest[i:i + 3]):
            rest = rest[:i + 1]
            break
    return _split_top(rest)


def line_id(item, quote_text):
    return hashlib.sha1(f"{item}|{quote_text or ''}".encode("utf-8")).hexdigest()[:10]


def segment_words(segs):
    """Every word of every segment, flat, each with its segment number and word number k."""
    out = []
    for s in segs or []:
        for w in s.get("words", []):
            out.append({**w, "seg": s["seg"]})
    return out


def look_at_lines(notes, segs, reel_words):
    """One line per quoted phrase in each LOOK AT item (or one per item with no quote), located in the clip
    (segment, from/to word numbers, source time) and in the reel (reel time)."""
    seg_words = segment_words(segs)
    lines = []
    for item in look_at_items(notes):
        for q in (_top_quotes(item) or [None]):
            line = {"id": line_id(item, q), "note": item, "quote": q, "source": None, "reel": None}
            if q:
                hit = find_phrase(seg_words, q)
                if hit:
                    a, b = seg_words[hit["first"]], seg_words[hit["last"]]
                    line["source"] = {"seg": a["seg"], "from": a.get("k"), "seg_to": b["seg"], "to": b.get("k"),
                                      "start": a["start"], "end": b["end"], "partial": hit["partial"]}
                line["reel"] = phrase_times(reel_words or [], q)
            lines.append(line)
    return lines


# ---------- compliance ----------

def live_flags(job, rid):
    """Compliance check on what the reel holds right now: its words, its chips, its post caption."""
    from . import lint
    rd = job.reel_dir(rid)
    words = load_json(rd / "words.json", []) or []
    plan = load_json(rd / "plan.json", {}) or {}
    texts = {"spoken": " ".join(w["text"] for w in words),
             "on_screen": lint.plan_text(plan) if plan else "",
             "caption": read_text(rd / "caption.txt")}
    try:
        return lint.check(texts)
    except Exception as e:  # a broken rules file shouldn't take the dashboard down
        return [{"where": "all", "text": "compliance check failed", "why": str(e)}]


def place_flags(flags, reel_words=None, source_words=None):
    out = []
    for f in flags:
        g = dict(f)
        first = f["text"].split(" + ")[0]
        g["reel_t"] = (phrase_times(reel_words or [], first) or {}).get("start")
        g["source_t"] = (phrase_times(source_words or [], first) or {}).get("start")
        out.append(g)
    return out


# ---------- Nick's files ----------

def notes_path(job, rid):
    return job.reel_dir(rid) / "nick-notes.md"


def decisions_path(job, rid):
    return job.reel_dir(rid) / "decisions.json"


def preferred_path():
    return studio_root() / "preferred-takes.json"


def load_decisions(job, rid):
    d = load_json(decisions_path(job, rid), {}) or {}
    return {ln["id"]: ln.get("decision") for ln in d.get("lines", []) if ln.get("id")}


def positions_path():
    return studio_root() / "board-positions.json"


def load_positions():
    return load_json(positions_path(), {}) or {}


def place_on_board(cards, positions=None):
    """Nick's drag-and-drop on the workflow board: board_lane = the column he dropped the card in, as long as the
    automation hasn't moved the reel on since (from_lane is where it really was at the time). Otherwise the card
    follows the automation again. Display only: no step runs, nothing in the job changes."""
    positions = load_positions() if positions is None else positions
    for c in cards:
        pos = positions.get(c["key"])
        moved = bool(pos) and pos.get("from_lane") == c.get("lane") and pos.get("lane") != c.get("lane")
        c["board_lane"] = pos["lane"] if moved else c.get("lane")
        c["moved"] = moved
    return cards


def move_card(key, lane):
    """Remember that Nick dragged a card to a column. Dropping it back on its real stage forgets the move."""
    lanes = [w["lane"] for w in WORKFLOW]
    if lane not in lanes:
        raise ValueError(f"no column {lane!r}")
    cards = {x["key"]: x for x in all_cards()}
    c = cards.get(key)
    if not c:
        raise FileNotFoundError(f"no card {key}")
    pos = {k: v for k, v in load_positions().items() if k in cards}  # forget cards that no longer exist
    if lane == c["lane"]:
        pos.pop(key, None)
    else:
        pos[key] = {"lane": lane, "from_lane": c["lane"], "at": studio.now()}
    save_json(positions_path(), pos)
    return pos.get(key)


def load_preferred():
    return load_json(preferred_path(), {}) or {}


def runs_path(job):
    return job.path / "dashboard-runs.json"


def last_runs(job):
    return load_json(runs_path(job), []) or []


# ---------- step states ----------

def _entry(job, step, rid):
    if step in REEL_STEPS:
        return job.data.get("reels", {}).get(rid, {}).get("steps", {}).get(step, {}) if rid else {}
    return job.data.get("steps", {}).get(step, {})


def step_states(job, rid=None):
    """[{step, state, at, why}] for the 9 steps. state: done | stale | waiting | hold | error | todo.
    stale = it ran, but something it depends on changed after it (re-run it)."""
    rd = job.reel_dir(rid) if rid else None
    plan = rd / "plan.json" if rd else None
    cap = rd / "caption.txt" if rd else None
    st, t = {}, {}
    for s in STEPS:
        e = _entry(job, s, rid) if s != "feedback" else {}
        st[s], t[s] = e.get("status"), ts(e.get("at"))
    if rd and plan.exists():
        st["graphics"], t["graphics"] = "done", mtime(plan)
    edl_t = mtime(job.path / "edl.json")

    stale = {
        "log": newer(t["intake"], t["log"]) and "the clip was taken in again after it",
        "select": (newer(t["log"], t["select"]) and "log was re-run after it (segment numbers may have changed)")
        or (newer(edl_t, t["select"]) and "edl.json changed after it"),
        "assemble": newer(t["select"], t["assemble"]) and "the paper edit changed after it",
        "graphics": plan is not None and plan.exists() and newer(t["assemble"], mtime(plan))
        and not newer(t["finish"], t["assemble"]) and "the rough cut was re-made after plan.json was written",
        "finish": (newer(t["assemble"], t["finish"]) and "the rough cut was re-made after it")
        or (plan is not None and newer(mtime(plan), t["finish"]) and "plan.json changed after it"),
        "qc": (newer(t["finish"], t["qc"]) and "the final render was re-made after it")
        or (cap is not None and newer(mtime(cap), t["qc"]) and "caption.txt changed after it"),
        "deliver": newer(t["qc"], t["deliver"]) and "qc was re-run after it",
    }
    out, upstream = [], None
    for s in STEPS:
        state = {"done": "done", "waiting": "waiting", "hold": "hold", "error": "error"}.get(st[s], "todo")
        w = ""
        if state == "done" and (stale.get(s) or upstream):
            state, w = "stale", stale.get(s) or f"{upstream} is out of date, so this is too"
        if state == "stale" and not upstream:
            upstream = s
        out.append({"step": s, "state": state, "at": _entry(job, s, rid).get("at") if s != "feedback" else None,
                    "why": w})
    return out


# =====================================================================================
# cards: one per reel (or per clip before select)
# =====================================================================================

def card(job, rid=None, lib=None, preferred=None):
    lib = lib if lib is not None else library()
    preferred = preferred if preferred is not None else load_preferred()
    clip = clip_name(job)
    states = step_states(job, rid)
    by = {s["step"]: s for s in states}
    current = next((s["step"] for s in states if s["state"] != "done"), "feedback")
    cur = by[current]
    rd = job.reel_dir(rid) if rid else None
    script = lib.get(rid.lower()) if rid else None
    reel_info = job.data.get("reels", {}).get(rid, {}) if rid else {}

    # lengths
    a_step = reel_info.get("steps", {}).get("assemble", {}) if rid else {}
    f_step = reel_info.get("steps", {}).get("finish", {}) if rid else {}
    length = a_step.get("duration") or job.data.get("steps", {}).get("intake", {}).get("duration")

    # LOOK AT lines and decisions
    edl = load_json(job.path / "edl.json", {}) or {}
    edl_reel = next((r for r in edl.get("reels", []) if r.get("id") == rid), None) if rid else None
    lines = []
    if edl_reel:
        lines = look_at_lines(edl_reel.get("notes", ""), load_json(job.path / "segments.json", []),
                              load_json(rd / "words.json", []))
    dec = load_decisions(job, rid) if rid else {}
    open_lines = [ln for ln in lines if dec.get(ln["id"]) in (None, "unsure")]
    cuts = [ln for ln in lines if dec.get(ln["id"]) == "cut"]
    dec_t = mtime(decisions_path(job, rid)) if rid else None
    select_t = ts(_entry(job, "select", None).get("at"))
    cuts_pending = bool(cuts) and newer(dec_t, select_t)

    notes_txt = read_text(notes_path(job, rid)).strip() if rid else ""
    notes_t = mtime(notes_path(job, rid)) if rid and notes_txt else None

    flags = live_flags(job, rid) if rid and (rd / "words.json").exists() else []
    log_flags = job.data.get("steps", {}).get("log", {}).get("spoken_flags", []) or []
    if not rid:
        flags = log_flags

    # last command run from the dashboard for the current step
    runs = [r for r in last_runs(job) if r.get("step") == current and (r.get("reel") in (rid, None))]
    failed_run = runs[-1] if runs and runs[-1].get("rc") not in (0, 2, None) \
        and not newer(ts(cur["at"]), ts(runs[-1].get("ended"))) else None

    who = f"{clip}" + (f" ({rid})" if rid else "")
    status, reason, prompt = "ready", "", ""
    if failed_run:
        status, reason = "failed", f"{current} failed (exit {failed_run['rc']}): " + \
            (failed_run.get("tail") or [""])[-1][:200]
    elif cur["state"] == "error":
        status, reason = "failed", f"{current} reported an error"
    elif cur["state"] == "hold":
        held = (_entry(job, current, rid).get("hold") or
                [f"\"{f['text']}\" - {f['why']}" for f in _entry(job, current, rid).get("compliance_flags", [])])
        status, reason = "hold", f"{current} HOLD: " + "; ".join(held)
    elif current == "select" and cur["state"] == "waiting":
        status, reason = "waiting", "approve the paper edit (or say what to change)"
    elif current in BLOCKED_BY_HOLD and flags:
        status, reason = "hold", "compliance: " + "; ".join(f"\"{f['text']}\" ({f['where']}) - {f['why']}" for f in flags)
    elif current == "intake":
        status, reason = "ready", "intake"
    elif current == "log":
        status, reason = "ready", "transcribe and split into segments"
    elif current == "select":
        if not (job.path / "edl.json").exists() or by["select"]["state"] == "stale" and "log" in by["select"]["why"]:
            status, reason = "claude", "choose the takes (edl.json)"
            prompt = f"Do the select step for {clip}: write edl.json and the paper edit, then stop for my approval."
        else:
            status, reason = "ready", "build the paper edit from edl.json"
    elif current == "assemble":
        status, reason = "ready", "make the rough cut"
    elif current == "graphics":
        if open_lines:
            n = len(open_lines)
            status = "waiting"
            reason = f"watch the rough cut and decide {n} LOOK AT line{'s' if n != 1 else ''}"
        elif cuts_pending:
            status, reason = "claude", f"apply your decisions ({len(cuts)} to cut)"
            prompt = (f"Apply my decisions.json for {who}: cut the lines I marked Cut using from/to in edl.json, "
                      f"re-run select" + (", read my nick-notes.md" if notes_txt else "") +
                      ", then stop for my approval of the paper edit.")
        else:
            status, reason = "claude", "write the graphics plan (plan.json)"
            prompt = f"Do the graphics step for {who}: write plan.json" + \
                (" (read my nick-notes.md first)" if notes_txt else "") + ", then run finish."
    elif current == "finish":
        status, reason = "ready", "final render (several minutes)"
    elif current == "qc":
        if not (rd / "caption.txt").exists():
            status, reason = "claude", "write the post caption (caption.txt)"
            prompt = f"Do the qc step for {who}: write caption.txt, then run qc."
        else:
            status, reason = "ready", "machine checks + contact sheet"
    elif current == "deliver":
        status, reason = "ready", "send to Drive 2 For Review (needs your confirm)"
    elif current == "feedback":
        if notes_t and newer(notes_t, ts(by["deliver"]["at"])):
            status, reason = "claude", "apply your review notes"
            prompt = f"Do the feedback step for {who}: read my nick-notes.md, fix the reel and add any rules."
        else:
            status, reason = "waiting", "watch it in Drive 2 For Review"

    lane = current
    if current == "select" and status == "waiting":
        lane = "approve"
    elif current == "graphics" and (open_lines or cuts_pending):
        lane = "review"
    elif current == "deliver" and status == "ready":
        lane = "deliver"
    elif current == "feedback" and status == "waiting":
        lane = "watch"

    pref = preferred.get(rid) if rid else None
    vids = video_versions(job, rid)
    return {
        "lane": lane, "video": {k: vids[0][k] for k in ("url", "name", "label")} if vids else None,
        "key": f"{job.name}/{rid}" if rid else job.name,
        "job": job.name, "reel": rid, "clip": clip,
        "script": rid, "topic": (script or {}).get("topic") or reel_info.get("title", ""),
        "length": round(length, 1) if length else None,
        "final_length": f_step.get("duration") if f_step else None,
        "current": current, "status": status, "reason": reason, "prompt": prompt,
        "steps": states, "stale": [s["step"] for s in states if s["state"] == "stale"],
        "flags": len(flags), "flag_list": flags,
        "look": len(lines), "look_open": len(open_lines), "look_cut": len(cuts),
        "notes": bool(notes_txt),
        "preferred": bool(pref and pref.get("job") == job.name),
    }


def all_cards():
    lib, pref = library(), load_preferred()
    cards = []
    for j in studio.all_jobs():
        reels = j.reels()
        if not reels:
            cards.append(card(j, None, lib, pref))
        for r in reels:
            try:
                cards.append(card(j, r, lib, pref))
            except Exception as e:  # one broken reel never hides the others
                cards.append({"key": f"{j.name}/{r}", "job": j.name, "reel": r, "clip": clip_name(j), "script": r,
                              "topic": "", "current": "assemble", "status": "failed",
                              "reason": f"dashboard couldn't read this reel: {e}", "steps": [], "stale": [],
                              "flags": 0, "look": 0, "look_open": 0, "look_cut": 0, "prompt": "", "flag_list": [],
                              "lane": "assemble", "video": None})
    return place_on_board(cards)


def checklist(cards):
    """Where the whole batch is in the 9 steps: done / now / next, with counts."""
    at = [STEPS.index(c["current"]) for c in cards if c.get("current") in STEPS]
    now_i = min(at) if at else None
    rows = []
    for i, s in enumerate(STEPS):
        done = sum(1 for c in cards for x in c.get("steps", []) if x["step"] == s and x["state"] == "done")
        here = [c for c in cards if c.get("current") == s]
        if now_i is None:
            mark = "todo"
        else:
            mark = "done" if i < now_i else "now" if i == now_i else "next" if i == now_i + 1 else "todo"
        counts = {}
        for c in here:
            counts[c["status"]] = counts.get(c["status"], 0) + 1
        rows.append({"step": s, "n": i + 1, "label": STEP_LABELS[s], "mark": mark, "done": done,
                     "total": len(cards), "here": len(here), "statuses": counts})
    return rows


# ---------- top bar ----------

_cache = {}
_cache_lock = threading.Lock()


def cached(key, fn, ttl):
    with _cache_lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
    val = fn()
    with _cache_lock:
        _cache[key] = (time.time(), val)
    return val


def inbox_status():
    from . import intake
    try:
        new = intake.find_new()
        return {"ok": True, "count": len(new), "names": [p.name for p in new]}
    except Exception as e:
        return {"ok": False, "count": 0, "names": [], "error": str(e)}


def doctor_status():
    from . import setup
    try:
        rows = setup.doctor()
        bad = [{"name": n, "detail": d} for n, ok, d in rows if not ok]
        return {"ok": not bad, "bad": bad, "rows": [{"name": n, "ok": ok, "detail": d} for n, ok, d in rows],
                "at": studio.now()}
    except Exception as e:
        return {"ok": False, "bad": [{"name": "doctor", "detail": str(e)}], "rows": [], "at": studio.now()}


def board():
    cards = all_cards()
    waiting = [{"key": c["key"], "clip": c["clip"], "reel": c["reel"], "status": c["status"], "reason": c["reason"]}
               for c in cards if c["status"] in ("waiting", "hold", "failed")]
    groups = {}
    for c in cards:
        if c["reel"]:
            groups.setdefault(c["reel"], []).append(c["key"])
    return {"cards": cards, "steps": [{"step": s, "label": STEP_LABELS[s], "n": i + 1} for i, s in enumerate(STEPS)],
            "workflow": WORKFLOW, "who": WHO, "glossary": GLOSSARY, "paths": paths(),
            "checklist": checklist(cards), "waiting": waiting,
            "alternates": {k: v for k, v in groups.items() if len(v) > 1},
            "inbox": cached("inbox", inbox_status, 30), "doctor": cached("doctor", doctor_status, 600),
            "running": RUNNER.active()}


# ---------- reel page ----------

def parse_paper_edit(text, rid):
    """This reel's section of paper-edit.md: intro lines, kept-text rows, and the closing notes."""
    sec, on = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            on = rid is None or line[3:].split(":")[0].strip() == rid
            if on:
                sec.append(line)
            continue
        if on:
            sec.append(line)
    intro, rows, after = [], [], []
    for line in sec:
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 3 and cells[0].isdigit():
                rows.append({"n": int(cells[0]), "seg": cells[1], "kept": " | ".join(cells[2:])})
        elif line.strip():
            (after if rows else intro).append(line.lstrip("# ").strip())
    return {"intro": intro, "rows": rows, "after": after}


def compare(script_text, said_text):
    s_words, m_words = (script_text or "").split(), (said_text or "").split()
    s_set = {t for w in s_words for t in norm(w)}
    m_set = {t for w in m_words for t in norm(w)}
    return {"script": [{"w": w, "hit": all(t in m_set for t in norm(w))} for w in s_words],
            "script_lines": [ln for ln in (script_text or "").splitlines()],
            "said": [{"w": w, "hit": all(t in s_set for t in norm(w))} for w in m_words]}


def media_url(job, path):
    rel = Path(path).resolve().relative_to(job.path.resolve()).as_posix()
    return f"/media/{quote(job.name)}/{quote(rel)}?v={int(mtime(path) or 0)}"


def video_versions(job, rid=None):
    """Every video of a reel, newest stage first: final render(s), rough cut, working copy of the clip.
    name = the file name it gets when Nick drags it out of the page."""
    clip, out = clip_name(job), []
    if rid:
        rd = job.reel_dir(rid)
        rough = rd / f"{rid} - rough cut.mp4"
        for f in sorted(rd.glob(f"{rid} - *.mp4")):
            if f != rough:
                style = f.stem.split(" - ", 1)[-1]
                out.append({"key": "final-" + style, "label": f"Final render ({style})", "timeline": "reel",
                            "url": media_url(job, f), "name": f"{clip} {rid} - final {style}.mp4"})
        if rough.exists():
            out.append({"key": "rough", "label": "Rough cut", "timeline": "reel", "url": media_url(job, rough),
                        "name": f"{clip} {rid} - rough cut.mp4"})
    if job.work.exists():
        out.append({"key": "work", "label": "Working copy (whole clip)", "timeline": "source",
                    "url": media_url(job, job.work), "name": f"{clip} - working copy.mp4"})
    return out


def _w(words):
    return [{"w": w["text"], "t": w["start"], "e": w["end"]} for w in words or []]


def reel_detail(job_name, rid=None):
    job = Job(jobs_root() / job_name)
    if not job.file.exists():
        raise FileNotFoundError(f"no job {job_name}")
    if rid and rid not in job.reels():
        raise FileNotFoundError(f"no reel {rid} in {job_name}")
    lib = library()
    c = place_on_board([card(job, rid, lib)])[0]
    rd = job.reel_dir(rid) if rid else None
    source_words = load_json(job.path / "words_source.json", []) or []
    reel_words = load_json(rd / "words.json", []) if rid else []
    segs = load_json(job.path / "segments.json", []) or []

    videos = list(reversed(video_versions(job, rid)))  # working copy, rough cut, final: the order they're made

    edl = load_json(job.path / "edl.json", {}) or {}
    edl_reel = next((r for r in edl.get("reels", []) if r.get("id") == rid), None) if rid else None
    notes = (edl_reel or {}).get("notes", "")
    lines = look_at_lines(notes, segs, reel_words) if edl_reel else []
    dec = load_decisions(job, rid) if rid else {}
    for ln in lines:
        ln["decision"] = dec.get(ln["id"])

    script = lib.get(rid.lower()) if rid else None
    said = " ".join(w["text"] for w in reel_words) if reel_words else ""
    paper = parse_paper_edit(read_text(job.path / "paper-edit.md"), rid)
    if not said:
        said = " ".join(r["kept"] for r in paper["rows"])

    recorded = []
    for f in job.data.get("steps", {}).get("log", {}).get("spoken_flags", []) or []:
        recorded.append({"step": "log", **f})
    if rid:
        for f in _entry(job, "finish", rid).get("compliance_flags", []) or []:
            recorded.append({"step": "finish", **f})
    qc = load_json(rd / "qc.json") if rid else None
    sheet = rd / f"{rid} - contact sheet.jpg" if rid else None
    alternates = []
    pref = load_preferred()
    if rid:
        for j in studio.all_jobs():
            if rid in j.reels():
                alternates.append({"job": j.name, "reel": rid, "clip": clip_name(j),
                                   "preferred": (pref.get(rid) or {}).get("job") == j.name,
                                   "length": j.data["reels"][rid].get("steps", {}).get("assemble", {}).get("duration")})
    shots = load_json(rd / "shots.json", []) if rid else []
    return {
        "card": c, "job": job.name, "reel": rid, "clip": clip_name(job),
        "source": job.data.get("source", {}).get("name"),
        "title": job.data.get("reels", {}).get(rid, {}).get("title", "") if rid else "",
        "script": script, "videos": videos,
        "words": {"source": _w(source_words), "reel": _w(reel_words)},
        "kept_ranges": [{"a": s["a"], "b": s["ve"]} for s in shots or [] if "a" in s and "ve" in s],
        "edl_notes": notes, "look": lines,
        "flags": {"live": place_flags(c["flag_list"], reel_words, source_words) if rid else [],
                  "recorded": place_flags(recorded, reel_words, source_words)},
        "paper": paper, "compare": compare((script or {}).get("exact", ""), said),
        "qc": qc, "contact_sheet": media_url(job, sheet) if sheet and sheet.exists() else None,
        "caption": read_text(rd / "caption.txt") if rid else "",
        "nick_notes": read_text(notes_path(job, rid)) if rid else "",
        "alternates": alternates, "actions": actions(job, rid, c),
        "runs": last_runs(job)[-8:], "running": RUNNER.active_for(job.name),
        "files": key_files(job, rid), "workflow": WORKFLOW, "who": WHO,
        "review_folder": _entry(job, "deliver", rid).get("folder") if rid else None,
        "layout_notes": job.data.get("steps", {}).get("log", {}).get("layout_notes", []),
        "intake_notes": job.data.get("steps", {}).get("intake", {}).get("notes", []),
    }


def paths():
    s = load_json(SETTINGS, {}) or {}
    return {"studio": str(studio_root()), "clips": str(jobs_root()), "code": str(ROOT),
            "drive": s.get("drive_root", ""), "preferred": str(preferred_path())}


FILES = [  # (where, name pattern, what it is), in the order Nick would look for them
    ("clip", "work.mp4", "Working copy of the whole clip"),
    ("clip", "paper-edit.md", "Paper edit: the takes Claude kept"),
    ("clip", "transcript.txt", "Transcript of the whole clip"),
    ("clip", "segments.md", "Transcript split into segments, with word numbers"),
    ("clip", "edl.json", "Claude's take choices (it edits this)"),
    ("reel", "{rid} - rough cut.mp4", "Rough cut"),
    ("reel", "{rid} - *.mp4", "Final render"),
    ("reel", "nick-notes.md", "Your notes"),
    ("reel", "decisions.json", "Your Keep / Cut / Not sure choices"),
    ("reel", "plan.json", "Graphics plan (Claude)"),
    ("reel", "caption.txt", "Post caption (Claude)"),
    ("reel", "{rid} - contact sheet.jpg", "Contact sheet (10 stills)"),
    ("reel", "qc.json", "QC results"),
]


def key_files(job, rid):
    out, seen = [], set()
    for where, pattern, what in FILES:
        if where == "reel" and not rid:
            continue
        folder = job.reel_dir(rid) if where == "reel" else job.path
        for f in sorted(folder.glob(pattern.format(rid=rid))):
            if f in seen or not f.is_file():
                continue
            seen.add(f)
            out.append({"what": what, "path": str(f.relative_to(studio_root())) if studio_root() in f.parents else str(f)})
    return out


def open_folder(target, job_name=None, rid=None):
    """Show a folder in Windows Explorer: the studio, a clip, a reel, or a delivered reel in Drive For Review."""
    s = load_json(SETTINGS, {}) or {}
    if target == "studio":
        folder = studio_root()
    elif target in ("clip", "reel", "review"):
        job = Job(jobs_root() / (job_name or ""))
        if not job.file.exists() or "/" in (job_name or "") or "\\" in (job_name or ""):
            raise FileNotFoundError(f"no clip {job_name}")
        if target == "clip":
            folder = job.path
        elif rid not in job.reels():
            raise FileNotFoundError(f"no reel {rid}")
        elif target == "reel":
            folder = job.reel_dir(rid)
        else:
            folder = Path(_entry(job, "deliver", rid).get("folder") or "")
            drive_root = Path(s.get("drive_root") or "/nonexistent")
            if not folder.exists() or drive_root.resolve() not in folder.resolve().parents:
                raise FileNotFoundError("this reel hasn't been delivered to 2 For Review yet")
    else:
        raise ValueError(f"can't open {target!r}")
    if not folder.exists():
        raise FileNotFoundError(f"{folder} doesn't exist yet")
    if not hasattr(os, "startfile"):
        raise ValueError(f"open it yourself: {folder}")
    os.startfile(str(folder))
    return folder


def actions(job, rid, c=None):
    """The step buttons for a reel page: what each would run, whether it's allowed, and why not."""
    c = c or card(job, rid)
    st = {s["step"]: s["state"] for s in c["steps"]}
    hold_reason = ""
    if c["flags"] and rid:
        hold_reason = "Compliance HOLD: " + "; ".join(f"\"{f['text']}\" - {f['why']}" for f in c["flag_list"])
    has_edl = (job.path / "edl.json").exists()
    rd = job.reel_dir(rid) if rid else None
    out = []

    def add(step, enabled, why="", confirm="", needs_typed=False):
        state = st.get(step if step != "approve" else "select", "todo")
        verb = "Run" if state in ("todo", "waiting") or c["current"] == step else "Re-run"
        if step == "approve":
            verb = "Approve"
        out.append({"step": step, "label": f"{verb} {STEP_LABELS.get(step, 'paper edit').lower()}"
                    if step != "approve" else "Approve paper edit",
                    "enabled": bool(enabled), "why": why, "confirm": confirm, "typed": needs_typed,
                    "current": c["current"] == step or (step == "approve" and c["current"] == "select"),
                    "state": state})

    add("log", st.get("intake") == "done", "" if st.get("intake") == "done" else "intake first",
        "Re-transcribe the whole clip. Segment numbers can change, so Claude may need to redo edl.json, "
        "and the paper edit will need your approval again." if st.get("log") != "todo" else
        "Transcribe the clip and split it into segments (a few minutes).")
    add("select", has_edl and st.get("log") in ("done", "stale"),
        "" if has_edl else "needs Claude: edl.json isn't written yet",
        "Rebuild the paper edit from edl.json. The clip goes back to 'waiting for Nick' until you approve again.")
    if rid or st.get("select") == "waiting":
        add("approve", st.get("select") == "waiting",
            "" if st.get("select") == "waiting" else "nothing waiting for approval",
            f"Approve the paper edit for {c['clip']} (all its reels). Assemble can run after this.")
    if rid:
        sel_ok = st.get("select") == "done"
        add("assemble", sel_ok, "" if sel_ok else "the paper edit isn't approved yet",
            f"Make the rough cut for {rid} from the approved paper edit (a minute or two).")
        fin_ok = st.get("assemble") in ("done", "stale") and not hold_reason
        add("finish", fin_ok, hold_reason or ("" if fin_ok else "assemble first"),
            f"Final render of {rid}: captions, graphics, music, loudness (several minutes)." +
            ("" if (rd / "plan.json").exists() else " There's no plan.json yet, so it renders without pop-ups."))
        has_report = any(rd.glob("report_*.json"))
        qc_ok = has_report and not hold_reason
        add("qc", qc_ok, hold_reason or ("" if has_report else "finish first"),
            f"Machine checks and contact sheet for {rid}." +
            ("" if (rd / "caption.txt").exists() else " caption.txt isn't written yet, so the caption isn't checked."))
        qc = load_json(rd / "qc.json") or {}
        d_why = hold_reason or ("" if qc.get("status") == "PASS" and st.get("qc") == "done" else
                                "qc must PASS first" if qc.get("status") != "HOLD" else "QC HOLD: " + "; ".join(qc.get("hold", [])))
        if not d_why and not (rd / "caption.txt").exists():
            d_why = "caption.txt is missing"
        add("deliver", not d_why, d_why,
            f"Send {rid} to Drive \"2 For Review\" and log the tracker change. Type the reel id to confirm.",
            needs_typed=True)
    return out


# =====================================================================================
# writers (only Nick's files)
# =====================================================================================

def _job_reel(job_name, rid):
    if not job_name or "/" in job_name or "\\" in job_name or job_name.startswith("."):
        raise ValueError("bad job name")
    job = Job(jobs_root() / job_name)
    if not job.file.exists():
        raise FileNotFoundError(f"no job {job_name}")
    if rid not in job.reels():
        raise FileNotFoundError(f"no reel {rid} in {job_name}")
    return job


def save_notes(job_name, rid, text):
    job = _job_reel(job_name, rid)
    p = notes_path(job, rid)
    p.parent.mkdir(parents=True, exist_ok=True)
    body = (text or "").replace("\r\n", "\n").rstrip()
    p.write_text(body + "\n" if body else "", encoding="utf-8")
    return p


def save_decisions(job_name, rid, decisions):
    """decisions: {line id: keep | cut | unsure | None}. Written with each line's place in the clip so the
    agent can turn a Cut into from/to in edl.json."""
    job = _job_reel(job_name, rid)
    for k, v in decisions.items():
        if v not in DECISIONS and v is not None:
            raise ValueError(f"decision must be one of {DECISIONS}, not {v!r}")
    edl = load_json(job.path / "edl.json", {}) or {}
    edl_reel = next((r for r in edl.get("reels", []) if r.get("id") == rid), None) or {}
    lines = look_at_lines(edl_reel.get("notes", ""), load_json(job.path / "segments.json", []),
                          load_json(job.reel_dir(rid) / "words.json", []))
    old = load_json(decisions_path(job, rid), {}) or {}
    old_lines = {ln["id"]: ln for ln in old.get("lines", [])}
    known = {ln["id"] for ln in lines}
    unknown = [k for k in decisions if k not in known and k not in old_lines]
    if unknown:
        raise ValueError(f"unknown LOOK AT line(s): {', '.join(unknown)}")
    out = []
    for ln in lines:
        d = decisions.get(ln["id"], old_lines.get(ln["id"], {}).get("decision"))
        out.append({"id": ln["id"], "decision": d, "quote": ln["quote"], "note": ln["note"],
                    "source": ln["source"], "reel_time": ln["reel"]})
    for k, ln in old_lines.items():  # lines that left the notes (the agent rewrote them): keep for the record
        if k not in known:
            out.append({**ln, "gone_from_notes": True})
    doc = {"job": job.name, "reel": rid, "clip": job.data.get("source", {}).get("name"), "updated": studio.now(),
           "how_to_apply": "For each line marked cut: trim it out in edl.json with from/to (source.seg, source.from "
                           "and source.to are segment and word numbers from segments.md; 'partial' means check the "
                           "exact end by ear), then run select and stop for Nick's approval. keep = leave it in. "
                           "unsure = Nick hasn't decided: leave it in and ask. Never change Mike's words.",
           "lines": out}
    save_json(decisions_path(job, rid), doc)
    return doc


def set_preferred(job_name, rid):
    """Star a take as the preferred one for its script; starring it again clears it."""
    _job_reel(job_name, rid)
    pref = load_preferred()
    if (pref.get(rid) or {}).get("job") == job_name:
        pref.pop(rid)
    else:
        pref[rid] = {"job": job_name, "reel": rid, "at": studio.now()}
    save_json(preferred_path(), pref)
    return pref


# =====================================================================================
# running steps
# =====================================================================================

class Busy(Exception):
    pass


class Runner:
    """Runs reel commands one at a time per job and keeps their output for the page to stream."""

    def __init__(self):
        self.lock = threading.Lock()
        self.runs = {}
        self.busy = {}

    def active(self):
        with self.lock:
            return [{k: r[k] for k in ("id", "job", "reel", "step", "started")}
                    for r in self.runs.values() if not r["done"]]

    def active_for(self, job_name):
        return [r for r in self.active() if r["job"] in (job_name, "*")]

    def start(self, lock_key, argv, job=None, reel=None, step=None, history=None):
        with self.lock:
            if lock_key in self.busy or (lock_key != "*" and "*" in self.busy):
                other = self.runs[self.busy.get(lock_key) or self.busy["*"]]
                raise Busy(f"{other['step']} is still running for {other['job']}; wait for it to finish")
            rid = uuid.uuid4().hex[:12]
            run = {"id": rid, "job": job or "*", "reel": reel, "step": step, "argv": argv, "lines": [],
                   "done": False, "rc": None, "started": studio.now(), "ended": None}
            self.runs[rid] = run
            self.busy[lock_key] = rid
        threading.Thread(target=self._go, args=(run, lock_key, history), daemon=True).start()
        return run

    def _go(self, run, lock_key, history):
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        cmd = [sys.executable, "-m", "reel", *run["argv"]]
        run["lines"].append("> python -m reel " + " ".join(f'"{a}"' if " " in a else a for a in run["argv"]))
        try:
            p = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                                 stdin=subprocess.DEVNULL)
            for raw in iter(p.stdout.readline, b""):
                run["lines"].append(raw.decode("utf-8", "replace").rstrip("\r\n"))
            run["rc"] = p.wait()
        except Exception as e:
            run["lines"].append(f"could not start: {e}")
            run["rc"] = -1
        run["ended"] = studio.now()
        run["lines"].append({0: "Done.", 2: "Finished with checks to look at (exit 2)."}.get(
            run["rc"], f"Failed (exit {run['rc']})."))
        run["done"] = True
        if history:
            try:
                history(run)
            except Exception:
                pass
        with self.lock:
            self.busy.pop(lock_key, None)

    def get(self, rid):
        return self.runs.get(rid)


RUNNER = Runner()


def record_run(job):
    def write(run):
        h = last_runs(job)
        h.append({"step": run["step"], "reel": run["reel"], "rc": run["rc"], "started": run["started"],
                  "ended": run["ended"], "tail": [x for x in run["lines"] if isinstance(x, str)][-40:]})
        save_json(runs_path(job), h[-30:])
    return write


def start_step(job_name, rid, step, typed=""):
    """Check a step button press against the job's state, then run it. Returns the run."""
    if step == "intake":
        return RUNNER.start("*", ["intake"], step="intake")
    if step not in JOB_COMMANDS | REEL_COMMANDS:
        raise ValueError(f"{step} isn't a button: it needs Claude")
    job = Job(jobs_root() / job_name)
    if not job.file.exists() or "/" in job_name or "\\" in job_name:
        raise FileNotFoundError(f"no job {job_name}")
    if step in REEL_COMMANDS and rid not in job.reels():
        raise FileNotFoundError(f"no reel {rid} in {job_name}")
    acts = {a["step"]: a for a in actions(job, rid)}
    a = acts.get(step)
    if not a or not a["enabled"]:
        raise PermissionError((a or {}).get("why") or f"{step} can't run now")
    if step == "deliver" and (typed or "").strip() != rid:
        raise PermissionError(f"type {rid} to confirm delivery")
    argv = [step, job.name] + (["--reel", rid] if step in REEL_COMMANDS else [])
    return RUNNER.start(job.name, argv, job=job.name, reel=rid if step in REEL_COMMANDS else None, step=step,
                        history=record_run(job))


# =====================================================================================
# web server
# =====================================================================================

class Handler(BaseHTTPRequestHandler):
    server_version = "ReelDashboard/1"

    def log_message(self, fmt, *args):  # quiet console
        pass

    # --- helpers
    def _host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        data = body if isinstance(body, bytes) else (
            json.dumps(body, ensure_ascii=False).encode("utf-8") if not isinstance(body, str) else body.encode("utf-8"))
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(data)
            except (ConnectionError, BrokenPipeError):
                pass

    def _err(self, code, msg):
        self._send(code, {"error": msg})

    # --- GET
    def do_GET(self):
        if not self._host_ok():
            return self._err(403, "local use only")
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self._static("index.html")
            if u.path.startswith("/static/"):
                return self._static(u.path[len("/static/"):])
            if u.path == "/api/ping":
                return self._send(200, {"app": "mike-reel-dashboard"})
            if u.path == "/api/board":
                return self._send(200, board())
            if u.path == "/api/reel":
                return self._send(200, reel_detail(q.get("job", ""), q.get("reel") or None))
            if u.path == "/api/run":
                run = RUNNER.get(q.get("id", ""))
                if not run:
                    return self._err(404, "no such run")
                since = int(q.get("since", 0))
                return self._send(200, {**{k: run[k] for k in ("id", "job", "reel", "step", "done", "rc")},
                                        "lines": run["lines"][since:], "next": len(run["lines"])})
            if u.path.startswith("/media/"):
                return self._media(u.path)
            return self._err(404, "not found")
        except FileNotFoundError as e:
            return self._err(404, str(e))
        except Exception as e:
            return self._err(500, f"{type(e).__name__}: {e}")

    do_HEAD = do_GET

    def _static(self, name):
        p = (STATIC / name).resolve()
        if STATIC.resolve() not in p.parents or not p.is_file():
            return self._err(404, "not found")
        ctype = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}.get(p.suffix, "application/octet-stream")
        return self._send(200, p.read_bytes(), ctype)

    def _media(self, path):
        parts = path[len("/media/"):].split("/", 1)
        if len(parts) != 2:
            return self._err(404, "not found")
        f = resolve_media(unquote(parts[0]), unquote(parts[1]))
        if not f:
            return self._err(404, "not found")
        size = f.stat().st_size
        rng = parse_range(self.headers.get("Range"), size)
        if rng == "bad":
            return self._send(416, b"", "text/plain", {"Content-Range": f"bytes */{size}"})
        start, end = rng or (0, size - 1)
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", MEDIA_TYPES[f.suffix.lower()])
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with open(f, "rb") as fh:
                fh.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = fh.read(min(256 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (ConnectionError, BrokenPipeError, OSError):
            pass  # the browser stops reading whenever it seeks

    # --- POST
    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-Reel-Dashboard") != "1":
            return self._err(403, "local dashboard only")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}") if n else {}
            u = urlparse(self.path).path
            if u == "/api/notes":
                save_notes(body.get("job"), body.get("reel"), body.get("text", ""))
                return self._send(200, {"ok": True, "saved": studio.now()})
            if u == "/api/decisions":
                doc = save_decisions(body.get("job"), body.get("reel"), body.get("decisions") or {})
                return self._send(200, {"ok": True, "saved": doc["updated"]})
            if u == "/api/move":
                return self._send(200, {"ok": True, "position": move_card(body.get("key", ""), body.get("lane"))})
            if u == "/api/preferred":
                return self._send(200, {"ok": True, "preferred": set_preferred(body.get("job"), body.get("reel"))})
            if u == "/api/run":
                run = start_step(body.get("job"), body.get("reel"), body.get("step"), body.get("typed", ""))
                return self._send(200, {"ok": True, "id": run["id"]})
            if u == "/api/open":
                f = open_folder(body.get("target"), body.get("job"), body.get("reel"))
                return self._send(200, {"ok": True, "opened": str(f)})
            if u == "/api/doctor":
                with _cache_lock:
                    _cache.pop("doctor", None)
                    _cache.pop("inbox", None)
                return self._send(200, {"ok": True, "doctor": cached("doctor", doctor_status, 600),
                                        "inbox": cached("inbox", inbox_status, 30)})
            return self._err(404, "not found")
        except Busy as e:
            return self._err(409, str(e))
        except PermissionError as e:
            return self._err(403, str(e))
        except (ValueError, FileNotFoundError) as e:
            return self._err(400, str(e))
        except Exception as e:
            return self._err(500, f"{type(e).__name__}: {e}")


def resolve_media(job_name, rel):
    """A video or image inside one job folder, or None. Nothing outside jobs/ is ever served."""
    root = jobs_root().resolve()
    try:
        f = (root / job_name / rel).resolve()
    except (OSError, ValueError):
        return None
    job_dir = (root / job_name).resolve()
    if job_dir.parent != root or job_dir not in f.parents:
        return None
    if f.suffix.lower() not in MEDIA_TYPES or not f.is_file():
        return None
    return f


def parse_range(header, size):
    """'bytes=a-b' -> (a, b) inclusive; None when there's no usable header; 'bad' when it can't be satisfied."""
    if not header or not header.startswith("bytes="):
        return None
    spec = header[6:].split(",")[0].strip()
    a, _, b = spec.partition("-")
    try:
        if a == "":
            n = int(b)
            if n <= 0:
                return "bad"
            return max(0, size - n), size - 1
        start = int(a)
        end = int(b) if b else size - 1
    except ValueError:
        return None
    if start >= size or start < 0:
        return "bad"
    return start, min(end, size - 1)


# =====================================================================================
# entry points
# =====================================================================================

def _already_running(port):
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=2) as r:
            return json.loads(r.read()).get("app") == "mike-reel-dashboard"
    except Exception:
        return False


def serve(port=PORT, open_browser=True):
    url = f"http://127.0.0.1:{port}/"
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        if _already_running(port):
            print(f"The dashboard is already running: {url}")
            if open_browser:
                webbrowser.open(url)
            return 0
        print(f"Port {port} is in use by something else. Try: python -m reel dashboard --port 8766")
        return 1
    httpd.daemon_threads = True
    print(f"Mike Reel Dashboard: {url}")
    print("Leave this window open while you use it. Close it (or press Ctrl+C) to stop.")
    threading.Thread(target=lambda: cached("doctor", doctor_status, 600), daemon=True).start()
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


def desktop_dir():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            return Path(os.path.expandvars(winreg.QueryValueEx(k, "Desktop")[0]))
    except Exception:
        return Path.home() / "Desktop"


LAUNCHER = "Open Dashboard.cmd"
SHORTCUT = "Mike Reels Dashboard.lnk"
OLD_DESKTOP_CMD = "Mike Reel Dashboard.cmd"  # the first version put a copy of the launcher on the Desktop


def launcher_text(python=None, repo=None, port=PORT):
    python = python or sys.executable
    repo = repo or ROOT
    return ("@echo off\r\n"
            "title Mike Reels Dashboard\r\n"
            "echo Starting the Mike Reels dashboard. Leave this window open while you use it; close it to stop.\r\n"
            f"cd /d \"{repo}\"\r\n"
            f"\"{python}\" -m reel dashboard --port {port}\r\n"
            "if errorlevel 1 pause\r\n")


def studio_readme(folder=None):
    folder = Path(folder) if folder else studio_root()
    s = load_json(SETTINGS, {}) or {}
    drive = s.get("drive_root") or "(the synced Drive folder Mike Reels)"
    L = ["MIKE REELS STUDIO", "=" * 17, "",
         "Double-click \"Open Dashboard\" (or \"Mike Reels Dashboard\" on the Desktop). It opens in the browser and",
         "shows what to do next. Everything here is made by the editor; you don't need to open these folders,",
         "but nothing is hidden: the dashboard's \"Files\" tab and \"Open folder\" buttons take you to each one.", "",
         "THE WORKFLOW (left to right on the board)", "-" * 41]
    for w in WORKFLOW:
        L += [f"{w['n']:>2}  {w['name']}   [{WHO[w['who']]}]", f"    {w['does']}", f"    What to do: {w['you']}", ""]
    L += ["Button = code you start with a button in the dashboard (or Claude runs it in a session).",
          "Claude  = judgment work: copy the dashboard's prompt into Claude Code (VS Code, the mike-reel-editor folder).",
          "You     = your checkpoints.", "",
          "WHERE THINGS ARE", "-" * 16,
          f"{folder}",
          "  Open Dashboard.cmd        starts the dashboard",
          "  START HERE.txt            this file",
          "  Clips\\                    one folder per raw clip: 2026-12-21_IMG_2790",
          "    work.mp4                working copy of the clip",
          "    paper-edit.md           the takes Claude kept (you approve it)",
          "    transcript.txt, segments.md, edl.json and other .json: the editor's working files",
          "    reels\\1.3B\\             one folder per reel cut from the clip (named by script id)",
          "      1.3B - rough cut.mp4  rough cut",
          "      1.3B - editor.mp4     final render",
          "      nick-notes.md         YOUR notes (written by the dashboard)",
          "      decisions.json        YOUR Keep / Cut / Not sure choices (written by the dashboard)",
          "      caption.txt, plan.json, qc.json, contact sheet: Claude's and the checks' files",
          "  preferred-takes.json      the takes you starred",
          "  tracker-updates.csv       Reel Tracker changes made at delivery", "",
          f"{drive}",
          "  1 Inbox -> 2 For Review -> 3 Approved -> 4 Posted   the hand-offs (Drive)",
          "  Raw Archive               original clips, never edited", "",
          f"{ROOT}",
          "  The editor's code (GitHub). Open this folder in VS Code to talk to Claude Code.", ""]
    return "\r\n".join(L)


def make_shortcut(lnk, target, workdir):
    """A normal Windows shortcut (.lnk), made with the WScript.Shell COM object PowerShell ships with."""
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK);$s.TargetPath=$env:TGT;"
          "$s.WorkingDirectory=$env:WD;$s.IconLocation='imageres.dll,18';"
          "$s.Description='Mike Reels dashboard';$s.Save()")
    env = {**os.environ, "LNK": str(lnk), "TGT": str(target), "WD": str(workdir)}
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env, check=True,
                   capture_output=True)
    return lnk


def install(folder=None, desktop=None):
    """Write Open Dashboard.cmd and START HERE.txt in the studio folder and a shortcut to it on the Desktop."""
    folder = Path(folder) if folder else studio_root()
    folder.mkdir(parents=True, exist_ok=True)
    launcher = folder / LAUNCHER
    launcher.write_bytes(launcher_text().encode("utf-8"))
    readme = folder / "START HERE.txt"
    readme.write_bytes(studio_readme(folder).encode("utf-8"))
    out = [launcher, readme]
    if os.name == "nt" and shutil.which("powershell"):
        desk = Path(desktop) if desktop else desktop_dir()
        out.append(make_shortcut(desk / SHORTCUT, launcher, folder))
        old = desk / OLD_DESKTOP_CMD
        if old.exists() and old.read_bytes().startswith(b"@echo off\r\ntitle Mike Reel Dashboard"):
            old.unlink()
    return out

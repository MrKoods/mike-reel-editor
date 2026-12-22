"""Step 3, select (the code half): turn the agent's edl.json into shot lists, and a paper edit for Nick to check.

edl.json (written by the agent from segments.md and library/scripts.json):
{
  "reels": [
    {"id": "1.1A", "segments": [
        {"seg": 4},                                 # keep segment 4 whole
        {"seg": 6, "from": 3},                      # start at word [3] (drops a false start)
        {"seg": 7, "to": 11},                       # stop after word [11]
        {"seg": 8, "join": true}                    # no cut before this one: keep the real pause
    ], "notes": "why these takes"}
  ],
  "unused": [{"seg": 1, "why": "false start"}, {"seg": 5, "why": "stumble, retaken in 6"}]
}
"join" keeps the pause between this segment and the previous kept one, so it only works when the
previous kept segment is the one right before it in the clip (seg - 1).
"""
import difflib
import re

from .shots import BEAT, HEAD, TAIL
from .studio import Job, load_json, save_json
from .config import LIBRARY


class EdlError(ValueError):
    pass


def _norm_words(text):
    return re.findall(r"[a-z0-9']+", text.lower().replace("\u2019", "'"))


def script_match(script_text, kept_text):
    """How much of the script made it in, and how much extra was kept. 1.0 = word for word."""
    s, k = _norm_words(script_text), _norm_words(kept_text)
    if not s:
        return {"coverage": None, "extra": None}
    sm = difflib.SequenceMatcher(None, s, k, autojunk=False)
    same = sum(b.size for b in sm.get_matching_blocks())
    return {"coverage": round(same / len(s), 3), "extra": round((len(k) - same) / max(1, len(k)), 3),
            "missing": [" ".join(s[i1:i2]) for op, i1, i2, j1, j2 in sm.get_opcodes() if op in ("delete", "replace")],
            "added": [" ".join(k[j1:j2]) for op, i1, i2, j1, j2 in sm.get_opcodes() if op in ("insert", "replace")]}


def trim(seg, frm=None, to=None):
    """A shot for part of a segment. Word timings come from the full-clip transcript."""
    ws = seg["words"]
    shot = {"a": seg["a"], "ve": seg["ve"], "sp_end": seg["sp_end"], "notes": list(seg["notes"])}
    if frm is not None:
        if not 0 <= frm < len(ws):
            raise EdlError(f"segment {seg['seg']}: from={frm} but it has words 0-{len(ws) - 1}")
        shot["a"] = round(max(seg["a"], ws[frm]["start"] - HEAD), 3)
    if to is not None:
        if not 0 <= to < len(ws):
            raise EdlError(f"segment {seg['seg']}: to={to} but it has words 0-{len(ws) - 1}")
        if frm is not None and to < frm:
            raise EdlError(f"segment {seg['seg']}: to ({to}) is before from ({frm})")
        end = ws[to]["end"]
        nxt = ws[to + 1]["start"] if to + 1 < len(ws) else None
        ve = min(seg["ve"], end + BEAT)
        if nxt is not None:
            ve = min(ve, nxt - 0.02)          # never show his mouth on a word we cut
        shot["sp_end"] = round(min(end + TAIL, ve), 3)
        shot["ve"] = round(max(ve, end + 0.05), 3)
    kept = ws[(frm or 0):(to + 1 if to is not None else None)]
    return shot, " ".join(w["text"] for w in kept)


def build_reel(reel, segs):
    by = {s["seg"]: s for s in segs}
    shots, texts, prev = [], [], None
    for item in reel.get("segments", []):
        n = item.get("seg")
        if n not in by:
            raise EdlError(f"reel {reel.get('id')}: no segment {n}")
        shot, text = trim(by[n], item.get("from"), item.get("to"))
        if item.get("join"):
            if prev is None or prev != n - 1 or item.get("from") is not None:
                raise EdlError(f"reel {reel.get('id')}: segment {n} can only join segment {n - 1} kept whole at its "
                               "start (no 'from')")
            last = shots[-1]
            shots[-1] = {"a": last["a"], "ve": shot["ve"], "sp_end": shot["sp_end"],
                         "notes": last["notes"] + shot["notes"], "joined": True}
        else:
            shots.append(shot)
        texts.append(text)
        prev = n
    if not shots:
        raise EdlError(f"reel {reel.get('id')}: no segments")
    return shots, " ".join(texts)


def _script(library, reel_id):
    for s in library:
        if s["id"].lower() == str(reel_id).lower():
            return s
    return None


def apply(job: Job, edl_path=None, min_coverage=0.85):
    edl_path = edl_path or job.path / "edl.json"
    edl = load_json(edl_path)
    if not edl:
        raise FileNotFoundError(f"{edl_path} missing: the agent writes it (see .claude/skills/select/SKILL.md)")
    segs = load_json(job.path / "segments.json")
    library = load_json(LIBRARY, [])
    used = set()
    results = []
    for reel in edl.get("reels", []):
        rid = reel["id"]
        shots, kept = build_reel(reel, segs)
        used |= {i["seg"] for i in reel["segments"]}
        sc = _script(library, rid)
        m = script_match(sc["exact"], kept) if sc else {"coverage": None}
        rd = job.reel_dir(rid)
        save_json(rd / "shots.json", shots)
        dur = sum(s["ve"] - s["a"] for s in shots)
        results.append({"id": rid, "title": sc["topic"] if sc else reel.get("title", ""), "shots": len(shots),
                        "seconds": round(dur, 1), "kept_text": kept, "match": m, "notes": reel.get("notes", ""),
                        "segments": reel["segments"], "direction": sc.get("direction", "") if sc else ""})
        job.data.setdefault("reels", {}).setdefault(rid, {})["title"] = results[-1]["title"]
    unused = {u["seg"]: u.get("why", "") for u in edl.get("unused", [])}
    missing = [s["seg"] for s in segs if s["seg"] not in used and s["seg"] not in unused]
    write_paper_edit(job, results, segs, unused, missing, min_coverage)
    low = [r["id"] for r in results if r["match"].get("coverage") is not None and r["match"]["coverage"] < min_coverage]
    unknown = [r["id"] for r in results if r["match"].get("coverage") is None]
    job.mark("select", "waiting", reels=[r["id"] for r in results], low_coverage=low, no_script=unknown,
             unaccounted_segments=missing)
    return results, low, unknown, missing


def write_paper_edit(job, results, segs, unused, missing, min_cov):
    src = job.data.get("source", {}).get("name", job.name)
    L = [f"# Paper edit: {src}", "",
         "Check this before rendering. Reply **approve** or say what to change (e.g. \"1.4A: use the first take of "
         "line 3\").", ""]
    for r in results:
        m = r["match"]
        cov = "no script in library" if m.get("coverage") is None else f"{m['coverage'] * 100:.0f}% of script words"
        flag = "  **CHECK**" if m.get("coverage") is not None and m["coverage"] < min_cov else ""
        L += [f"## {r['id']}: {r['title']}", f"{r['shots']} shots, about {r['seconds']} s. Script match: {cov}{flag}", ""]
        if r["direction"]:
            L.append(f"Direction: {r['direction']}")
        if r["notes"]:
            L.append(f"Why these takes: {r['notes']}")
        L += ["", "| # | Segment | Kept |", "|---|---|---|"]
        by = {s["seg"]: s for s in segs}
        for k, item in enumerate(r["segments"], 1):
            s = by[item["seg"]]
            ws = s["words"][(item.get("from") or 0):(item["to"] + 1 if item.get("to") is not None else None)]
            how = []
            if item.get("from") is not None:
                how.append(f"from [{item['from']}]")
            if item.get("to") is not None:
                how.append(f"to [{item['to']}]")
            if item.get("join"):
                how.append("pause kept, no cut")
            L.append(f"| {k} | {item['seg']} {' '.join(how)} | {' '.join(w['text'] for w in ws)} |")
        if m.get("missing"):
            L += ["", "Script words not found: " + "; ".join(f"\"{x}\"" for x in m["missing"][:8])]
        if m.get("added"):
            L += ["Extra words kept: " + "; ".join(f"\"{x}\"" for x in m["added"][:8])]
        L.append("")
    if unused:
        L += ["## Not used", ""] + [f"- Segment {n}: {why}" for n, why in sorted(unused.items())] + [""]
    if missing:
        L += ["## Not accounted for (agent must explain)", ""] + [f"- Segment {n}" for n in missing] + [""]
    (job.path / "paper-edit.md").write_text("\n".join(L), encoding="utf-8")

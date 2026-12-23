"""Step 8, deliver: put a passed reel where Nick reviews it, and record the tracker change.

Copies the final video, caption.txt and contact sheet to Drive "2 For Review/<id> - <title>/" and
appends a row to tracker-updates.csv in the studio folder, which the agent then applies to the Reel Tracker with its Google
Sheets tool (see .claude/skills/deliver/SKILL.md).
"""
import csv
import re
import shutil
import time
from pathlib import Path

from .config import STUDIO
from .studio import Job, drive, here, load_json

TRACKER_LOG = STUDIO / "tracker-updates.csv"


def safe_name(s):
    """Letters, digits, spaces and . _ - only (Drive for Desktop and Windows both accept these)."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w .\-]", "", s, flags=re.UNICODE)).strip()


def record_tracker(reel_id, status, note):
    new = not TRACKER_LOG.exists()
    TRACKER_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(TRACKER_LOG, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["when", "reel", "new status", "note", "applied"])
        w.writerow([time.strftime("%Y-%m-%d %H:%M"), reel_id, status, note, "no"])


def run(job: Job, reel_id, style_name, force=False, dest_root=None):
    rd = job.reel_dir(reel_id)
    qc = load_json(rd / "qc.json")
    if not qc:
        raise FileNotFoundError(f"run qc on {reel_id} first")
    if qc["status"] != "PASS" and not force:
        raise RuntimeError(f"{reel_id} is on HOLD: " + "; ".join(qc["hold"]))
    cap = rd / "caption.txt"
    if not cap.exists():
        raise FileNotFoundError(f"{cap} missing: write the caption first (deliver skill)")
    title = job.data.get("reels", {}).get(reel_id, {}).get("title", "")
    folder = (Path(dest_root) if dest_root else drive("review")) / safe_name(f"{reel_id} - {title}" if title else reel_id)
    folder.mkdir(parents=True, exist_ok=True)
    final = here(qc["file"], rd)
    shutil.copyfile(final, folder / safe_name(f"{reel_id} - {title}.mp4" if title else f"{reel_id}.mp4"))
    shutil.copyfile(cap, folder / "caption.txt")
    sheet = here(qc.get("contact_sheet"), rd)
    if sheet and sheet.exists():
        shutil.copyfile(sheet, folder / "contact sheet.jpg")
    summary = [f"{reel_id} - {title}", f"Style: {style_name}", f"Length: {qc['duration']} s, loudness {qc['loudness_lufs']} LUFS",
               f"QC: {qc['status']}"] + [f"warning: {w}" for w in qc["warnings"]] + [f"HOLD: {h}" for h in qc["hold"]]
    (folder / "qc.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
    record_tracker(reel_id, "Edited", f"In 2 For Review ({time.strftime('%d %b %Y')}), from {job.data['source']['name']}")
    job.mark("deliver", "done", reel=reel_id, folder=str(folder))
    return folder

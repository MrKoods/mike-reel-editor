"""reel: Mike's automated reel editor. The agent (Claude Code) runs these; see CLAUDE.md for the order.

  python -m reel setup --drive "<Mike Reels folder>"   once: models, settings, Drive folders, studio folder
  python -m reel setup --studio-only [--studio DIR]    make/move the studio folder (the work) + shortcuts
  python -m reel doctor                                check every tool is installed
  python -m reel status                                every job and its next step
  python -m reel intake [--keep]                       step 1: Inbox clips -> jobs
  python -m reel log JOB                               step 2: transcript, segments, face position
  python -m reel select JOB                            step 3: edl.json -> paper-edit.md + shot lists
  python -m reel approve JOB                           Nick approved the paper edit
  python -m reel assemble JOB --reel ID                step 4: rough cut (fast, no graphics)
  python -m reel finish JOB --reel ID                  steps 5-6: sound, captions, graphics, final render
  python -m reel qc JOB --reel ID                      step 7: machine checks + contact sheet
  python -m reel deliver JOB --reel ID                 step 8: copy to Drive 2 For Review, log tracker change
  python -m reel lint TEXT_OR_FILE                     compliance check on any text
  python -m reel dashboard [--install-shortcut]        Nick's dashboard in the browser (localhost);
                                                       --install-shortcut rewrites the launcher + Desktop shortcut
JOB is a job folder name or the raw clip name (IMG_2786). --style defaults to studio.json's default_style.
"""
import argparse
import json
import sys
from pathlib import Path

from . import edl, intake, lint, pipeline, qc, deliver, setup
from .studio import Job, all_jobs, load_json
from .config import SETTINGS


def _style(a):
    return a.style or (load_json(SETTINGS, {}) or {}).get("default_style", "editor")


def _reels(job, a):
    return [a.reel] if a.reel else job.reels()


def cmd_status(_a):
    jobs = all_jobs()
    if not jobs:
        print("No jobs yet. Put clips in the Drive Inbox and run: python -m reel intake")
        return 0
    for j in jobs:
        step, reel = j.next_step()
        nxt = "all delivered" if step is None else f"next: {step}" + (f" ({reel})" if reel else "")
        sel = j.status("select")
        if sel == "waiting":
            nxt = "waiting for Nick to approve paper-edit.md"
        print(f"{j.name:32} {j.data.get('source', {}).get('name', ''):14} {nxt}")
        for r in j.reels():
            done = [s for s, v in j.data["reels"][r].get("steps", {}).items() if v["status"] == "done"]
            held = [s for s, v in j.data["reels"][r].get("steps", {}).items() if v["status"] == "hold"]
            extra = f"  HOLD at {', '.join(held)}" if held else ""
            print(f"    {r:8} done: {', '.join(done) or '-'}{extra}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="reel", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup"); s.add_argument("--drive")
    s.add_argument("--studio", help="the work folder (default: Documents\\Mike Reels Studio)")
    s.add_argument("--studio-only", action="store_true", help="only make/move the studio folder and shortcuts")
    sub.add_parser("doctor"); sub.add_parser("status")
    i = sub.add_parser("intake"); i.add_argument("--keep", action="store_true", help="leave originals in the Inbox")
    i.add_argument("--inbox")
    for name in ("log", "select", "approve"):
        p = sub.add_parser(name); p.add_argument("job")
    for name in ("assemble", "finish", "qc", "deliver"):
        p = sub.add_parser(name); p.add_argument("job"); p.add_argument("--reel"); p.add_argument("--style")
        if name == "finish":
            p.add_argument("--plan"); p.add_argument("--workers")
        if name == "deliver":
            p.add_argument("--force", action="store_true", help="deliver even if QC held it (Nick's call)")
    l = sub.add_parser("lint"); l.add_argument("text")
    d = sub.add_parser("dashboard"); d.add_argument("--port", type=int, default=8765)
    d.add_argument("--no-browser", action="store_true"); d.add_argument("--install-shortcut", action="store_true")
    a = ap.parse_args(argv)

    if a.cmd == "setup" and a.studio_only:
        print(f"Studio folder: {setup.studio(a.studio)}")
        return 0
    if a.cmd in ("setup", "doctor"):
        rows = setup.run(a.drive, studio_path=a.studio) if a.cmd == "setup" else setup.doctor()
        bad = 0
        for name, ok, detail in rows:
            print(f"  {'ok ' if ok else 'XX '} {name:28} {detail}")
            bad += not ok
        print("\nAll set." if not bad else f"\n{bad} thing(s) to fix.")
        return 1 if bad else 0
    if a.cmd == "status":
        return cmd_status(a)
    if a.cmd == "dashboard":
        from . import dashboard
        if a.install_shortcut:
            for f in dashboard.install():
                print(f"  wrote {f}")
            return 0
        return dashboard.serve(a.port, open_browser=not a.no_browser)
    if a.cmd == "intake":
        jobs = intake.run(a.inbox, archive=not a.keep)
        for j in jobs:
            for n in j.data["steps"]["intake"].get("notes", []):
                print(f"  {j.name}: {n}")
        print(f"{len(jobs)} job(s) created. Next: python -m reel log <job>")
        return 0
    if a.cmd == "lint":
        t = Path(a.text).read_text(encoding="utf-8") if Path(a.text).exists() else a.text
        flags = lint.check({"text": t})
        print(json.dumps(flags, indent=2) if flags else "clean")
        return 2 if flags else 0

    job = Job.find(a.job)
    if a.cmd == "log":
        r = pipeline.log_clip(job)
        print(f"{len(r['segments'])} segments -> {job.path / 'segments.md'}")
        for f in r["flags"]:
            print(f"  FLAG (spoken): \"{f['text']}\" - {f['why']}")
        for n in r["layout"]["notes"]:
            print(f"  layout: {n}")
        return 0
    if a.cmd == "select":
        res, low, unknown, missing = edl.apply(job)
        for r in res:
            cov = r["match"].get("coverage")
            print(f"  {r['id']}: {r['shots']} shots, {r['seconds']} s, script match "
                  f"{'n/a' if cov is None else f'{cov * 100:.0f}%'}")
        if low:
            print(f"  CHECK: low script match for {', '.join(low)}")
        if unknown:
            print(f"  CHECK: not in library/scripts.json: {', '.join(unknown)}")
        if missing:
            print(f"  CHECK: segments not used or explained: {missing}")
        print(f"Paper edit: {job.path / 'paper-edit.md'}  (waiting for Nick)")
        return 2 if (low or missing) else 0
    if a.cmd == "approve":
        job.mark("select", "done", approved_by="Nick")
        print("Paper edit approved.")
        return 0

    if job.status("select") != "done" and a.cmd in ("assemble", "finish"):
        print("The paper edit isn't approved yet (python -m reel approve JOB after Nick says so).")
        return 2
    style, rc = _style(a), 0
    for rid in _reels(job, a):
        if a.cmd == "assemble":
            m = pipeline.assemble(job, rid, style)
            print(f"  {rid}: rough cut {m['duration']:.1f} s -> {job.reel_dir(rid) / (rid + ' - rough cut.mp4')}")
        elif a.cmd == "finish":
            r = pipeline.finish(job, rid, style, a.plan, workers=a.workers)
            print(f"  {rid}: {r['duration']:.1f} s, {r['loudness_lufs']} LUFS, {r['render_minutes']} min -> {r['file']}")
            for w in r["warnings"]:
                print(f"    warning: {w}")
            for f in r["compliance_flags"]:
                print(f"    FLAG ({f['where']}): \"{f['text']}\" - {f['why']}"); rc = 2
        elif a.cmd == "qc":
            r = qc.run(job, rid, style)
            print(f"  {rid}: {r['status']}")
            for h in r["hold"]:
                print(f"    HOLD: {h}"); rc = 2
            for w in r["warnings"]:
                print(f"    warning: {w}")
        elif a.cmd == "deliver":
            f = deliver.run(job, rid, style, force=a.force)
            print(f"  {rid}: delivered to {f}")
    return rc


if __name__ == "__main__":
    sys.exit(main())

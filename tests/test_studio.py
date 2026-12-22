"""Tests for the new steps: select (edl -> shots + paper edit), job state, intake, assemble, qc, deliver.
Synthetic clips only (ffmpeg test pattern + tone): no speech model, no HyperFrames."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Point jobs and settings at a temp folder with a fake synced Drive."""
    import reel.config as C
    import reel.studio as S
    import reel.deliver as D
    import reel.intake as I
    drive = tmp_path / "Mike Reels"
    for f in C.DRIVE_FOLDERS.values():
        (drive / f).mkdir(parents=True)
    jobs = tmp_path / "jobs"
    settings = tmp_path / "studio.json"
    settings.write_text(json.dumps({"drive_root": str(drive), "default_style": "raw"}))
    for m in (C, S, I):
        monkeypatch.setattr(m, "JOBS", jobs, raising=False)
    monkeypatch.setattr(S, "SETTINGS", settings)
    monkeypatch.setattr(D, "TRACKER_LOG", jobs / "tracker-updates.csv")
    return {"drive": drive, "jobs": jobs}


def seg(n, a, words, gap=0.15):
    ws, t = [], a
    for k, w in enumerate(words.split()):
        ws.append({"k": k, "text": w, "start": round(t, 3), "end": round(t + 0.3, 3)})
        t += 0.3 + gap
    end = ws[-1]["end"]
    return {"seg": n, "a": round(a - 0.08, 3), "ve": round(end + 0.45, 3), "sp_end": round(end + 0.05, 3),
            "notes": [], "text": words, "words": ws}


SEGS = [seg(1, 0.5, "Could your family um"), seg(2, 3.0, "Could your family keep the house"),
        seg(3, 7.0, "Not forever."), seg(4, 9.0, "Just the next six months.")]


def test_trim_from_and_to():
    from reel.edl import trim
    shot, text = trim(SEGS[1], frm=1, to=3)
    assert text == "your family keep"
    w = SEGS[1]["words"]
    assert shot["a"] == pytest.approx(w[1]["start"] - 0.08, abs=1e-3)
    assert shot["ve"] < w[4]["start"]          # never shows the next (cut) word
    assert shot["sp_end"] <= shot["ve"]


def test_join_keeps_pause_and_rejects_non_adjacent():
    from reel.edl import EdlError, build_reel
    shots, text = build_reel({"id": "x", "segments": [{"seg": 2}, {"seg": 3, "join": True}]}, SEGS)
    assert len(shots) == 1 and shots[0]["a"] == SEGS[1]["a"] and shots[0]["ve"] == SEGS[2]["ve"]
    assert text == "Could your family keep the house Not forever."
    with pytest.raises(EdlError):
        build_reel({"id": "x", "segments": [{"seg": 2}, {"seg": 4, "join": True}]}, SEGS)
    with pytest.raises(EdlError):
        build_reel({"id": "x", "segments": [{"seg": 9}]}, SEGS)


def test_script_match_scores_coverage():
    from reel.edl import script_match
    m = script_match("Could your family keep the house? Not forever.", "Could your family keep the house Not forever.")
    assert m["coverage"] == 1.0 and m["extra"] == 0
    m = script_match("Could your family keep the house? Not forever.", "Could your family um keep the house")
    assert m["coverage"] < 0.85 and "not forever" in m["missing"] and "um" in m["added"]


def test_apply_writes_paper_edit_and_waits(env, monkeypatch):
    import reel.edl as E
    from reel.studio import Job, save_json
    lib = env["jobs"].parent / "scripts.json"
    save_json(lib, [{"id": "1.1A", "topic": "Could they keep the house?", "direction": "Pause after the first line.",
                     "exact": "Could your family keep the house\nNot forever.\nJust the next six months."}])
    monkeypatch.setattr(E, "LIBRARY", lib)
    job = Job(env["jobs"] / "2026-12-20_IMG_1")
    job.data = {"source": {"name": "IMG_1.MOV"}}
    job.mark("intake", "done"); job.mark("log", "done")
    save_json(job.path / "segments.json", SEGS)
    save_json(job.path / "edl.json", {"reels": [{"id": "1.1A", "segments": [{"seg": 2}, {"seg": 3, "join": True}, {"seg": 4}],
                                                 "notes": "second take of line 1"}],
                                      "unused": [{"seg": 1, "why": "false start"}]})
    res, low, unknown, missing = E.apply(job)
    assert res[0]["match"]["coverage"] == 1.0 and not low and not unknown and not missing
    pe = (job.path / "paper-edit.md").read_text(encoding="utf-8")
    assert "1.1A" in pe and "pause kept" in pe and "false start" in pe
    assert json.loads((job.reel_dir("1.1A") / "shots.json").read_text())[0]["joined"]
    j = Job(job.path)
    assert j.status("select") == "waiting" and j.next_step() == ("select", None)


def test_unexplained_segment_is_reported(env, monkeypatch):
    import reel.edl as E
    from reel.studio import Job, save_json
    monkeypatch.setattr(E, "LIBRARY", env["jobs"].parent / "none.json")
    job = Job(env["jobs"] / "j2")
    job.save()
    save_json(job.path / "segments.json", SEGS)
    save_json(job.path / "edl.json", {"reels": [{"id": "9.9Z", "segments": [{"seg": 2}]}]})
    _, _, unknown, missing = E.apply(job)
    assert unknown == ["9.9Z"] and missing == [1, 3, 4]


def test_safe_name():
    from reel.deliver import safe_name
    assert safe_name("1.4A - What people get wrong about cost?") == "1.4A - What people get wrong about cost"
    assert safe_name("4.1A - Who gets your 401(k)?") == "4.1A - Who gets your 401k"


ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


def make_clip(path, sec=20, w=1080, h=1920):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={w}x{h}:r=30:d={sec}",
                    "-f", "lavfi", "-i", f"sine=f=220:d={sec}", "-c:v", "libx264", "-preset", "ultrafast",
                    "-c:a", "aac", "-shortest", str(path)], check=True)


@ffmpeg
def test_intake_assemble_qc_deliver(env):
    """End to end without speech or graphics: intake -> hand-made shots -> rough cut -> qc -> deliver."""
    from reel import intake, pipeline, qc, deliver
    from reel.studio import Job, save_json
    clip = env["drive"] / "1 Inbox" / "IMG_9999.MOV"
    make_clip(clip)
    jobs = intake.run()
    assert len(jobs) == 1 and not clip.exists() and (env["drive"] / "Raw Archive" / "IMG_9999.MOV").exists()
    assert intake.find_new() == []            # already ingested: not picked up twice
    job = jobs[0]
    assert job.work.exists() and job.status("intake") == "done"
    save_json(job.path / "words_source.json", [])
    shots = [{"a": 0.0, "ve": 8.0, "sp_end": 7.9, "notes": []}, {"a": 10.0, "ve": 18.0, "sp_end": 17.9, "notes": []}]
    save_json(job.reel_dir("1.1A") / "shots.json", shots)
    job.data.setdefault("reels", {})["1.1A"] = {"title": "Could they keep the house?"}
    job.mark("log", "done"); job.mark("select", "done")
    pipeline._shot_words = lambda *a, **k: [[], []]          # no speech model here
    meta = pipeline.assemble(job, "1.1A", "raw")
    rough = job.reel_dir("1.1A") / "1.1A - rough cut.mp4"
    assert rough.exists() and abs(meta["duration"] - 16.0) < 0.1
    # stand in for finish: loudness-normalise the rough cut as the final reel
    final = job.reel_dir("1.1A") / "1.1A - raw.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(rough), "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1",
                    "-ar", "48000", str(final)], check=True)
    save_json(job.reel_dir("1.1A") / "report_raw.json", {"file": str(final), "compliance_flags": [], "warnings": []})
    (job.reel_dir("1.1A") / "caption.txt").write_text("Could your family keep the house?\nEducational only, not advice for your situation.\n#lifeinsurance")
    r = qc.run(job, "1.1A", "raw")
    assert r["status"] == "PASS", r
    assert Path(r["contact_sheet"]).exists()
    folder = deliver.run(job, "1.1A", "raw")
    assert (folder / "caption.txt").exists() and any(folder.glob("*.mp4"))
    assert "Edited" in (env["jobs"] / "tracker-updates.csv").read_text()
    job = Job(job.path); job.mark("graphics", "done", reel="1.1A"); job.mark("finish", "done", reel="1.1A")
    assert job.next_step() == (None, None)


@ffmpeg
def test_qc_holds_on_compliance_caption(tmp_path):
    from reel import qc
    p = tmp_path / "x.mp4"
    make_clip(p, sec=16)
    r = qc.check_file(p, caption="This is guaranteed income.")
    assert r["status"] == "HOLD" and any("guaranteed" in h for h in r["hold"])


def test_write_segments_numbers_words(env):
    from reel.pipeline import write_segments
    from reel.studio import Job
    job = Job(env["jobs"] / "j3"); job.save()
    sh = [{"a": 0.4, "ve": 2.0, "sp_end": 1.6, "notes": []}, {"a": 3.0, "ve": 4.5, "sp_end": 4.1, "notes": ["x"]}]
    words = [{"text": t, "start": s, "end": s + .3} for t, s in (("Say", .5), ("a", .9), ("number.", 1.2), ("Got", 3.1), ("it?", 3.6))]
    segs = write_segments(job, sh, words)
    assert [s["text"] for s in segs] == ["Say a number.", "Got it?"]
    md = (job.path / "segments.md").read_text(encoding="utf-8")
    assert "[0]Got [1]it?" in md and "pause before: 1.4 s" in md

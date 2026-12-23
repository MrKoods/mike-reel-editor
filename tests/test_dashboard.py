"""Tests for the dashboard's file readers and writers (reel/dashboard.py). Temp job folders only: no video,
no speech model, and nothing in the real jobs/ folder is touched."""
import json
import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import reel.dashboard as D  # noqa: E402


NOTES = ('Full take kept. IMPROVISED. LOOK AT: the ending "find a policy such as the Whole Life" names policy '
         'types (FLAGGED: "premium" is banned; really); "as you can see... make the most money" is return talk; '
         'the take never covers the tradeoffs. Without it the take ends on "...that you live in today."')
TEXT = ("So you want to find a policy such as the Whole Life that fits. As you can see here you can make the most "
        "money possible. Talk to a financial advisor today. That you live in today.")


def _words(text, t0=0.0):
    out, t = [], t0
    for w in text.split():
        out.append({"text": w, "start": round(t, 3), "end": round(t + 0.3, 3)})
        t += 0.4
    return out


def _at(epoch):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(epoch))


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    import reel.studio as S
    root = tmp_path / "studio" / "Clips"
    root.mkdir(parents=True)
    monkeypatch.setattr(S, "JOBS", root)
    monkeypatch.setattr(S, "STUDIO", root.parent)
    return root


def make_job(root, name="2026-12-21_IMG_1000", reel="1.3B", notes=NOTES, text=TEXT, base=None):
    """A job at 'assemble done', its steps a minute apart, plus every file the dashboard reads."""
    base = base or time.time() - 3600
    jd = root / name
    rd = jd / "reels" / reel
    rd.mkdir(parents=True)
    src = _words(text, 2.0)
    segs = [{"seg": 1, "a": 1.9, "ve": src[-1]["end"] + 0.4, "text": text,
             "words": [{**w, "k": k} for k, w in enumerate(src)]}]
    (jd / "segments.json").write_text(json.dumps(segs))
    (jd / "words_source.json").write_text(json.dumps(src))
    (jd / "edl.json").write_text(json.dumps({"reels": [{"id": reel, "segments": [{"seg": 1}], "notes": notes}],
                                             "unused": []}))
    os.utime(jd / "edl.json", (base + 100, base + 100))
    (rd / "words.json").write_text(json.dumps(_words(text, 0.1)))
    (rd / "shots.json").write_text(json.dumps([{"a": 1.9, "ve": 40.0}]))
    (jd / "paper-edit.md").write_text(
        f"# Paper edit: IMG_1000.MOV\n\nCheck this.\n\n## {reel}: Is your old policy still enough?\n"
        "1 shots, about 30 s.\n\n| # | Segment | Kept |\n|---|---|---|\n| 1 | 1  | So you want to find |\n\n"
        "Script words not found: \"x\"\n\n## 9.9Z: Other\n| 1 | 2 | other reel |\n", encoding="utf-8")
    job = {"job": name, "source": {"name": "IMG_1000.MOV"},
           "steps": {"intake": {"status": "done", "at": _at(base), "duration": 40.0},
                     "log": {"status": "done", "at": _at(base + 60), "spoken_flags": []},
                     "select": {"status": "done", "at": _at(base + 120), "approved_by": "Nick"}},
           "reels": {reel: {"title": "Is your old policy still enough?",
                            "steps": {"assemble": {"status": "done", "at": _at(base + 180), "duration": 30.4}}}}}
    (jd / "job.json").write_text(json.dumps(job))
    return D.Job(jd)


# ---------- LOOK AT notes ----------

def test_look_at_items_split_and_stop_at_full_stop():
    items = D.look_at_items(NOTES)
    assert len(items) == 3
    assert items[0].startswith('the ending "find a policy')
    assert "(FLAGGED" in items[0]                         # ; inside brackets doesn't split
    assert items[2] == "the take never covers the tradeoffs."  # "Without it..." isn't a LOOK AT item
    assert D.look_at_items("no notes here") == []


def test_quotes_inside_brackets_are_not_lines():
    assert D._top_quotes(D.look_at_items(NOTES)[0]) == ["find a policy such as the Whole Life"]


def test_find_phrase_exact_ellipsis_prefix_and_missing():
    ws = _words(TEXT)
    hit = D.find_phrase(ws, "find a policy such as the Whole Life")
    assert (ws[hit["first"]]["text"], ws[hit["last"]]["text"], hit["partial"]) == ("find", "Life", False)
    hit = D.find_phrase(ws, "as you can see... make the most money")
    assert ws[hit["first"]]["text"] == "As" and ws[hit["last"]]["text"] == "money" and not hit["partial"]
    hit = D.find_phrase(ws, "Talk to a financial advisor tomorrow and next week")  # only the start matches
    assert ws[hit["first"]]["text"] == "Talk" and hit["partial"]
    assert D.find_phrase(ws, "So you want to find...")["partial"] is True  # trails off: check the exact end
    assert D.find_phrase(ws, "nothing like this at all") is None


def test_look_at_lines_place_in_clip_and_reel(jobs):
    job = make_job(jobs)
    edl = json.loads((job.path / "edl.json").read_text())
    lines = D.look_at_lines(edl["reels"][0]["notes"], json.loads((job.path / "segments.json").read_text()),
                            json.loads((job.reel_dir("1.3B") / "words.json").read_text()))
    assert [ln["quote"] for ln in lines] == ["find a policy such as the Whole Life", "as you can see... make the most money", None]
    first = lines[0]
    assert first["source"]["seg"] == 1 and (first["source"]["from"], first["source"]["to"]) == (4, 11)
    assert first["source"]["start"] == pytest.approx(2.0 + 4 * 0.4)
    assert first["reel"]["start"] == pytest.approx(0.1 + 4 * 0.4)
    assert lines[2]["source"] is None and lines[2]["note"].startswith("the take never")
    assert len({ln["id"] for ln in lines}) == 3


# ---------- states and cards ----------

def test_batch1_shape_waits_for_nick_on_look_at(jobs):
    job = make_job(jobs)
    c = D.card(job, "1.3B", lib={}, preferred={})
    assert c["current"] == "graphics" and c["status"] == "waiting" and c["lane"] == "review"
    assert "decide 3 LOOK AT lines" in c["reason"]
    assert c["flags"] == 1  # "financial advisor" is in the reel's words
    states = {s["step"]: s["state"] for s in c["steps"]}
    assert [states[s] for s in ("intake", "log", "select", "assemble")] == ["done"] * 4


def test_decisions_move_card_to_claude(jobs):
    job = make_job(jobs)
    ids = [ln["id"] for ln in D.reel_detail(job.name, "1.3B")["look"]]
    D.save_decisions(job.name, "1.3B", {ids[0]: "keep", ids[1]: "keep", ids[2]: "unsure"})
    assert D.card(job, "1.3B", {}, {})["status"] == "waiting"  # "not sure" is still open
    D.save_decisions(job.name, "1.3B", {ids[2]: "keep"})
    c = D.card(job, "1.3B", {}, {})
    assert c["status"] == "claude" and "plan.json" in c["prompt"] and c["lane"] == "graphics"
    D.save_decisions(job.name, "1.3B", {ids[0]: "cut"})
    c = D.card(job, "1.3B", {}, {})
    assert c["status"] == "claude" and "Apply my decisions.json for IMG_1000 (1.3B)" in c["prompt"]
    assert c["lane"] == "review"  # still part of Nick's review until Claude has applied it


def test_rerun_select_makes_later_steps_out_of_date(jobs):
    job = make_job(jobs)
    job.data["steps"]["select"]["at"] = _at(time.time())  # select re-run after the rough cut
    job.save()
    states = {s["step"]: s for s in D.step_states(job, "1.3B")}
    assert states["assemble"]["state"] == "stale" and "paper edit changed" in states["assemble"]["why"]
    assert D.card(job, "1.3B", {}, {})["current"] == "assemble"


def test_edited_edl_makes_select_out_of_date(jobs):
    job = make_job(jobs)
    os.utime(job.path / "edl.json", None)  # Claude edited edl.json just now
    states = {s["step"]: s["state"] for s in D.step_states(job, "1.3B")}
    assert states["select"] == "stale" and states["assemble"] == "stale"


def test_compliance_hold_blocks_finish_qc_deliver(jobs):
    job = make_job(jobs)
    acts = {a["step"]: a for a in D.actions(job, "1.3B")}
    for s in ("finish", "qc", "deliver"):
        assert not acts[s]["enabled"] and "financial advisor" in acts[s]["why"]
    assert acts["assemble"]["enabled"] and acts["log"]["enabled"]
    with pytest.raises(PermissionError, match="HOLD"):
        D.start_step(job.name, "1.3B", "finish")


def test_clean_reel_can_finish_but_not_deliver_before_qc(jobs):
    job = make_job(jobs, text="So you want to find a policy such as the Whole Life that fits.")
    acts = {a["step"]: a for a in D.actions(job, "1.3B")}
    assert acts["finish"]["enabled"]
    assert not acts["deliver"]["enabled"] and acts["deliver"]["typed"]
    with pytest.raises(ValueError, match="needs Claude"):
        D.start_step(job.name, "1.3B", "graphics")


def test_deliver_needs_typed_reel_id(jobs, monkeypatch):
    job = make_job(jobs, text="So you want to find a policy.")
    rd = job.reel_dir("1.3B")
    (rd / "caption.txt").write_text("caption")
    (rd / "qc.json").write_text(json.dumps({"status": "PASS", "hold": [], "warnings": []}))
    t = time.time()
    job.data["reels"]["1.3B"]["steps"].update({k: {"status": "done", "at": _at(t + i)} for i, k in
                                              enumerate(("finish", "qc"))})
    job.save()
    os.utime(rd / "caption.txt", (t - 5, t - 5))
    started = []
    monkeypatch.setattr(D.RUNNER, "start", lambda *a, **k: started.append(a) or {"id": "x"})
    with pytest.raises(PermissionError, match="type 1.3B"):
        D.start_step(job.name, "1.3B", "deliver", typed="")
    D.start_step(job.name, "1.3B", "deliver", typed="1.3B")
    assert started[0][1] == ["deliver", job.name, "--reel", "1.3B"]


def test_checklist_done_now_next(jobs):
    make_job(jobs)
    rows = {r["step"]: r for r in D.checklist(D.all_cards())}
    assert rows["assemble"]["mark"] == "done" and rows["assemble"]["done"] == 1
    assert rows["graphics"]["mark"] == "now" and rows["graphics"]["statuses"] == {"waiting": 1}
    assert rows["finish"]["mark"] == "next" and rows["qc"]["mark"] == "todo"


def test_paper_edit_section_for_one_reel():
    text = ("# Paper edit\n\n## 1.3B: Title\nintro line\n\n| # | Segment | Kept |\n|---|---|---|\n"
            "| 1 | 1  | kept words |\n\nScript words not found: x\n## 9.9Z: Other\n| 1 | 2 | other |\n")
    p = D.parse_paper_edit(text, "1.3B")
    assert p["rows"] == [{"n": 1, "seg": "1", "kept": "kept words"}]
    assert "intro line" in p["intro"] and p["after"] == ["Script words not found: x"]


def test_compare_marks_missing_and_extra_words():
    c = D.compare("Could your family keep the house", "Could your family stay in the house")
    assert [w["w"] for w in c["script"] if not w["hit"]] == ["keep"]
    assert [w["w"] for w in c["said"] if not w["hit"]] == ["stay", "in"]


def test_reel_detail_lists_versions_and_flags(jobs):
    job = make_job(jobs)
    (job.reel_dir("1.3B") / "1.3B - rough cut.mp4").write_bytes(b"x")
    (job.path / "work.mp4").write_bytes(b"x")
    d = D.reel_detail(job.name, "1.3B")
    assert [v["key"] for v in d["videos"]] == ["work", "rough"]
    assert d["videos"][1]["url"].startswith(f"/media/{job.name}/reels/1.3B/1.3B%20-%20rough%20cut.mp4")
    live = d["flags"]["live"][0]
    assert live["text"] == "financial advisor" and live["reel_t"] is not None and live["source_t"] is not None


# ---------- writers ----------

def test_save_notes(jobs):
    job = make_job(jobs)
    p = D.save_notes(job.name, "1.3B", "Cut the ending.\r\nKeep the rest.  ")
    assert p == job.reel_dir("1.3B") / "nick-notes.md"
    assert p.read_text(encoding="utf-8") == "Cut the ending.\nKeep the rest.\n"
    with pytest.raises(FileNotFoundError):
        D.save_notes(job.name, "9.9Z", "x")
    with pytest.raises(ValueError):
        D.save_notes("../evil", "1.3B", "x")


def test_save_decisions_file_shape_and_validation(jobs):
    job = make_job(jobs)
    ids = [ln["id"] for ln in D.reel_detail(job.name, "1.3B")["look"]]
    D.save_decisions(job.name, "1.3B", {ids[0]: "cut"})
    D.save_decisions(job.name, "1.3B", {ids[1]: "keep"})  # merges with the earlier choice
    doc = json.loads((job.reel_dir("1.3B") / "decisions.json").read_text(encoding="utf-8"))
    assert doc["reel"] == "1.3B" and doc["clip"] == "IMG_1000.MOV" and "from/to" in doc["how_to_apply"]
    by = {ln["id"]: ln for ln in doc["lines"]}
    assert by[ids[0]]["decision"] == "cut" and by[ids[0]]["source"]["from"] == 4
    assert by[ids[1]]["decision"] == "keep" and by[ids[2]]["decision"] is None
    with pytest.raises(ValueError, match="decision must be"):
        D.save_decisions(job.name, "1.3B", {ids[0]: "delete"})
    with pytest.raises(ValueError, match="unknown"):
        D.save_decisions(job.name, "1.3B", {"nope": "keep"})


def test_preferred_take_toggles(jobs):
    a = make_job(jobs, "2026-12-21_IMG_1000")
    b = make_job(jobs, "2026-12-21_IMG_1001")
    D.set_preferred(a.name, "1.3B")
    assert D.load_preferred()["1.3B"]["job"] == a.name
    D.set_preferred(b.name, "1.3B")
    assert D.load_preferred()["1.3B"]["job"] == b.name
    assert D.card(b, "1.3B")["preferred"] and not D.card(a, "1.3B")["preferred"]
    D.set_preferred(b.name, "1.3B")
    assert "1.3B" not in D.load_preferred()
    assert D.board()["alternates"]["1.3B"] == [f"{a.name}/1.3B", f"{b.name}/1.3B"]


# ---------- serving ----------

def test_parse_range():
    assert D.parse_range(None, 100) is None
    assert D.parse_range("bytes=0-9", 100) == (0, 9)
    assert D.parse_range("bytes=90-", 100) == (90, 99)
    assert D.parse_range("bytes=-10", 100) == (90, 99)
    assert D.parse_range("bytes=50-500", 100) == (50, 99)
    assert D.parse_range("bytes=100-", 100) == "bad"


def test_resolve_media_stays_inside_the_job(jobs):
    job = make_job(jobs)
    (job.path / "work.mp4").write_bytes(b"x")
    (jobs / "secret.mp4").write_bytes(b"x")
    assert D.resolve_media(job.name, "work.mp4") == (job.path / "work.mp4").resolve()
    assert D.resolve_media(job.name, "../secret.mp4") is None
    assert D.resolve_media("..", "jobs/secret.mp4") is None
    assert D.resolve_media(job.name, "job.json") is None   # only video and pictures


def test_runner_one_command_per_job():
    r = D.Runner()
    done = []
    run = r.start("jobA", ["lint", "hello there"], job="jobA", step="qc", history=done.append)
    with pytest.raises(D.Busy):
        r.start("jobA", ["lint", "x"], job="jobA", step="qc")
    for _ in range(300):
        if run["done"]:
            break
        time.sleep(0.05)
    assert run["done"] and run["rc"] == 0 and "clean" in run["lines"] and done
    r.start("jobA", ["lint", "x"], job="jobA", step="qc")  # free again


def test_preferred_lives_in_the_studio_folder(jobs):
    job = make_job(jobs)
    D.set_preferred(job.name, "1.3B")
    assert (jobs.parent / "preferred-takes.json").exists()


def test_select_waiting_is_the_approve_lane(jobs):
    job = make_job(jobs)
    job.data["steps"]["select"] = {"status": "waiting", "at": _at(time.time())}
    job.save()
    c = D.card(job, "1.3B", {}, {})
    assert c["current"] == "select" and c["lane"] == "approve" and c["status"] == "waiting"


def test_workflow_has_every_step_and_three_checkpoints():
    lanes = [w["lane"] for w in D.WORKFLOW]
    assert [x for x in lanes if x in D.STEPS] == D.STEPS
    assert [w["lane"] for w in D.WORKFLOW if w["who"] == "you" and w["lane"] not in D.STEPS] == ["approve", "review", "watch"]
    assert all(w["does"] and w["you"] for w in D.WORKFLOW)


def test_key_files_relative_to_studio(jobs):
    job = make_job(jobs)
    D.save_notes(job.name, "1.3B", "hi")
    files = {f["what"]: f["path"] for f in D.key_files(job, "1.3B")}
    assert files["Your notes"] == str(Path("Clips") / job.name / "reels" / "1.3B" / "nick-notes.md")
    assert "Paper edit: the takes Claude kept" in files


def test_open_folder_refuses_unknown_places(jobs, monkeypatch):
    job = make_job(jobs)
    opened = []
    monkeypatch.setattr(D.os, "startfile", lambda p: opened.append(p), raising=False)
    assert D.open_folder("reel", job.name, "1.3B") == job.reel_dir("1.3B")
    with pytest.raises(ValueError):
        D.open_folder("C:\\Windows")
    with pytest.raises(FileNotFoundError):
        D.open_folder("clip", "..")
    with pytest.raises(FileNotFoundError, match="delivered"):
        D.open_folder("review", job.name, "1.3B")
    assert opened == [str(job.reel_dir("1.3B"))]


def test_config_reads_the_studio_folder(tmp_path, monkeypatch):
    import reel.config as C
    st = tmp_path / "studio.json"
    monkeypatch.setattr(C, "SETTINGS", st)
    monkeypatch.delenv("REEL_JOBS", raising=False)
    st.write_text(json.dumps({"drive_root": "x", "studio": str(tmp_path / "Mike Reels Studio")}))
    assert C._folders() == (tmp_path / "Mike Reels Studio", tmp_path / "Mike Reels Studio" / "Clips")
    st.write_text(json.dumps({"drive_root": "x"}))
    assert C._folders() == (C.ROOT / "jobs", C.ROOT / "jobs")  # before setup --studio: as it was
    monkeypatch.setenv("REEL_JOBS", str(tmp_path / "j"))
    assert C._folders() == (tmp_path / "j", tmp_path / "j")


def test_setup_studio_moves_old_jobs_and_installs(tmp_path, monkeypatch):
    import reel.setup as SU
    repo = tmp_path / "repo"
    (repo / "jobs" / "2026-12-21_IMG_1").mkdir(parents=True)
    (repo / "jobs" / "2026-12-21_IMG_1" / "job.json").write_text("{}")
    (repo / "jobs" / "tracker-updates.csv").write_text("when,reel\n")
    settings = repo / "studio.json"
    settings.write_text(json.dumps({"drive_root": "G:/x"}))
    monkeypatch.setattr(SU, "ROOT", repo)
    monkeypatch.setattr(SU, "SETTINGS", settings)
    monkeypatch.setattr(D, "SETTINGS", settings)
    shortcuts = []
    monkeypatch.setattr(D, "make_shortcut", lambda lnk, target, wd: shortcuts.append((lnk, target)) or lnk)
    monkeypatch.setattr(D, "desktop_dir", lambda: tmp_path / "Desktop")
    folder = SU.studio(tmp_path / "Mike Reels Studio", log=lambda *_: None)
    assert (folder / "Clips" / "2026-12-21_IMG_1" / "job.json").exists()
    assert (folder / "tracker-updates.csv").exists() and not (repo / "jobs").exists()
    assert json.loads(settings.read_text())["studio"] == str(folder)
    assert str(folder) in json.loads((repo / ".claude" / "settings.local.json").read_text())["permissions"]["additionalDirectories"]
    assert (folder / "Open Dashboard.cmd").read_bytes().startswith(b"@echo off")
    readme = (folder / "START HERE.txt").read_text(encoding="utf-8")
    assert "Review rough cut" in readme and "nick-notes.md" in readme
    if os.name == "nt":
        assert shortcuts and shortcuts[0][1] == folder / "Open Dashboard.cmd"
    SU.studio(tmp_path / "Mike Reels Studio", log=lambda *_: None)  # safe to run again


def test_launcher_text():
    t = D.launcher_text(python=r"C:\Py\python.exe", repo=r"C:\repo")
    assert 'cd /d "C:\\repo"' in t and '"C:\\Py\\python.exe" -m reel dashboard' in t and t.endswith("\r\n")


def test_card_drags_its_newest_video(jobs):
    job = make_job(jobs)
    rd = job.reel_dir("1.3B")
    (job.path / "work.mp4").write_bytes(b"x")
    assert D.card(job, "1.3B", {}, {})["video"]["name"] == "IMG_1000 - working copy.mp4"
    (rd / "1.3B - rough cut.mp4").write_bytes(b"x")
    assert D.card(job, "1.3B", {}, {})["video"]["name"] == "IMG_1000 1.3B - rough cut.mp4"
    (rd / "1.3B - editor.mp4").write_bytes(b"x")
    v = D.card(job, "1.3B", {}, {})["video"]
    assert v["name"] == "IMG_1000 1.3B - final editor.mp4" and v["url"].startswith(f"/media/{job.name}/reels/1.3B/")
    keys = [x["key"] for x in D.reel_detail(job.name, "1.3B")["videos"]]
    assert keys == ["work", "rough", "final-editor"]  # player tabs in the order they're made


def test_moving_a_card_is_display_only_and_automation_takes_over(jobs):
    job = make_job(jobs)
    key = f"{job.name}/1.3B"
    before = json.loads((job.path / "job.json").read_text())
    D.move_card(key, "log")
    c = next(x for x in D.all_cards() if x["key"] == key)
    assert c["board_lane"] == "log" and c["moved"] and c["lane"] == "review"   # real stage unchanged
    assert json.loads((job.path / "job.json").read_text()) == before          # no step touched
    assert (jobs.parent / "board-positions.json").exists()
    D.move_card(key, "intake")
    assert next(x for x in D.all_cards() if x["key"] == key)["board_lane"] == "intake"
    # the automation moves the reel on (Nick decides its LOOK AT lines): the card follows it again
    ids = [ln["id"] for ln in D.reel_detail(job.name, "1.3B")["look"]]
    D.save_decisions(job.name, "1.3B", {i: "keep" for i in ids})
    c = next(x for x in D.all_cards() if x["key"] == key)
    assert c["lane"] == "graphics" and c["board_lane"] == "graphics" and not c["moved"]


def test_dropping_a_card_back_on_its_real_stage_forgets_the_move(jobs):
    job = make_job(jobs)
    key = f"{job.name}/1.3B"
    D.move_card(key, "finish")
    D.move_card(key, "review")
    assert key not in D.load_positions()
    with pytest.raises(ValueError, match="no column"):
        D.move_card(key, "posted")
    with pytest.raises(FileNotFoundError):
        D.move_card("nope/1.3B", "log")

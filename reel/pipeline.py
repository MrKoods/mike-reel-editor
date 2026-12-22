"""The editing steps that run code. Judgment steps (select, graphics plan, caption) are written by the agent
as files (edl.json, plan.json, caption.txt); these functions read them.

  log       work.mp4 -> words_source.json, shots.json, layout.json, segments.json/.md
  assemble  reel shots -> cut/clip.mp4 (rough cut: cuts, transitions, grade, voice)
  finish    rough cut + plan -> "<reel> - <style>.mp4" (captions, graphics, music, sfx, loudness)
"""
import difflib
import shutil
import time
from pathlib import Path

from . import audio, compose, cut, enhance, hf, layout, lint, media, mix, motion, shots, transcribe
from .config import STYLES
from .studio import Job, load_json, save_json


def load_style(name):
    p = STYLES / f"{name}.json"
    if not p.exists():
        raise FileNotFoundError(f"no style {name!r}; have: {', '.join(x.stem for x in STYLES.glob('*.json'))}")
    return load_json(p)


# ---------- step 2: log ----------

def segment_words(sh, words):
    """Words (with their index in words_source) that fall inside each shot."""
    out = []
    for s in sh:
        ws = [dict(w, i=i) for i, w in enumerate(words) if s["a"] - 0.05 <= w["start"] < s["sp_end"] + 0.05]
        out.append(ws)
    return out


def write_segments(job, sh, words):
    segs = []
    for n, (s, ws) in enumerate(zip(sh, segment_words(sh, words)), 1):
        segs.append({"seg": n, "a": s["a"], "ve": s["ve"], "sp_end": s["sp_end"], "notes": s["notes"],
                     "text": " ".join(w["text"] for w in ws),
                     "words": [{"k": k, "text": w["text"], "start": w["start"], "end": w["end"]} for k, w in enumerate(ws)]})
    save_json(job.path / "segments.json", segs)
    lines = [f"# Segments in {job.data.get('source', {}).get('name', job.name)}", "",
             "Each segment is one stretch of talking between pauses of 0.7 s or more. Word numbers [k] are used",
             "in edl.json to trim a segment (from / to). See .claude/skills/select/SKILL.md.", ""]
    for g in segs:
        gap = ""
        if g["seg"] > 1:
            gap = f"   (pause before: {g['a'] - segs[g['seg'] - 2]['sp_end']:.1f} s)"
        lines.append(f"## Segment {g['seg']}   {g['a']:.2f}s to {g['ve']:.2f}s   ({g['ve'] - g['a']:.1f} s){gap}")
        lines.append(" ".join(f"[{w['k']}]{w['text']}" for w in g["words"]) or "(no words)")
        for nt in g["notes"]:
            lines.append(f"> note: {nt}")
        lines.append("")
    (job.path / "segments.md").write_text("\n".join(lines), encoding="utf-8")
    return segs


def log_clip(job: Job, log=print):
    out, work = job.path, job.work
    if not work.exists():
        raise FileNotFoundError(f"{work} missing: run intake first")
    dur = media.duration(work)
    log("  transcribing")
    a = media.pcm(work)
    words = transcribe.words_from_pcm(a)
    save_json(out / "words_source.json", words)
    log("  finding speech and Mike's movements")
    isl = audio.speech_islands(a, words, shots.CUT_GAP)
    mask = motion.moving_mask(motion.pose_scores(work))
    sh = shots.plan_shots(isl, mask, dur)
    save_json(out / "shots.json", sh)
    log("  measuring where his face sits")
    lay = layout.measure(work)
    save_json(out / "layout.json", lay)
    text = " ".join(w["text"] for w in words)
    (out / "transcript.txt").write_text(text + "\n", encoding="utf-8")
    segs = write_segments(job, sh, words)
    flags = lint.check({"spoken": text})
    job.mark("log", "done", duration=round(dur, 2), segments=len(segs), spoken_flags=flags,
             layout_notes=lay["notes"])
    return {"segments": segs, "flags": flags, "layout": lay}


# ---------- step 4: assemble ----------

def _shot_words(work, source, sh, cache):
    """Words for each shot, timed from the shot's own start (cached per reel)."""
    cached = load_json(cache)
    if cached and cached.get("shots") == sh:
        return cached["words"]
    per = []
    for s in sh:
        end = min(s["sp_end"] + 0.06, s["ve"])
        ws = transcribe.words_from_pcm(media.pcm(work, s["a"], end - s["a"]))
        near = [w for w in source if s["a"] - 0.5 <= w["start"] <= end + 0.5]
        per.append(reconcile(ws, near) if near else ws)
    save_json(cache, {"shots": sh, "words": per})
    return per


def _tok(t):
    return t.lower().strip(".,?!:;\"'")


def reconcile(shot_words, source_words):
    """Keep the shot transcript's timing, but where it disagrees word-for-word with the full-clip
    transcript (which heard each word with more context), use the full-clip word."""
    a, b = [_tok(w["text"]) for w in shot_words], [_tok(w["text"]) for w in source_words]
    out = [dict(w) for w in shot_words]
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "replace" and i2 - i1 == j2 - j1:
            for k in range(i2 - i1):
                out[i1 + k]["text"] = source_words[j1 + k]["text"]
    return out


def _timeline_words(per, meta, sh):
    words = []
    for ws, t0, s in zip(per, meta["shot_starts"], sh):
        lim = t0 + (s["sp_end"] - s["a"]) + 0.06
        for w in ws:
            st, en = t0 + w["start"], min(t0 + w["end"], lim)
            if st >= lim:
                continue
            words.append({"text": w["text"], "start": round(st, 3), "end": round(max(en, st + 0.06), 3)})
    return words


def assemble(job: Job, reel_id, style_name, log=print):
    rd = job.reel_dir(reel_id)
    sh = load_json(rd / "shots.json")
    if not sh:
        raise FileNotFoundError(f"{rd / 'shots.json'} missing: run select first")
    style = load_style(style_name)
    cd = rd / "cut"
    cd.mkdir(parents=True, exist_ok=True)
    log(f"  [{reel_id}] cutting {len(sh)} shots ({style['transition']})")
    meta = cut.render(job.work, sh, cd / "cut_v.mp4", cd / "cut_a.wav", style.get("grade"),
                      transition=style["transition"], swipe=style.get("swipe", 0.2))
    cleaned = enhance.voice(cd / "cut_a.wav")
    cut.mux(cd / "cut_v.mp4", cd / "cut_a.wav", cd / "clip.mp4")
    for f in ("cut_v.mp4", "cut_a.wav"):
        (cd / f).unlink()
    meta.update({"style": style_name, "transition": style["transition"], "voice_cleanup": cleaned})
    save_json(cd / "meta.json", meta)
    shutil.copyfile(cd / "clip.mp4", rd / f"{reel_id} - rough cut.mp4")
    log(f"  [{reel_id}] timing the reel's words (for captions and the graphics plan)")
    source = load_json(job.path / "words_source.json", [])
    words = _timeline_words(_shot_words(job.work, source, sh, rd / "words_shots.json"), meta, sh)
    save_json(rd / "words.json", words)
    (rd / "words.txt").write_text(" ".join(f"{w['text']}@{w['start']:.2f}" for w in words) + "\n", encoding="utf-8")
    job.mark("assemble", "done", reel=reel_id, duration=meta["duration"], style=style_name, voice_cleanup=cleaned)
    return meta


# ---------- step 6: finish (graphics, sound, render) ----------

def finish(job: Job, reel_id, style_name, plan_path=None, workers=None, log=print):
    t_start = time.time()
    rd = job.reel_dir(reel_id)
    style = load_style(style_name)
    meta = load_json(rd / "cut" / "meta.json")
    if not meta or meta.get("style") != style_name:
        meta = assemble(job, reel_id, style_name, log=log)
    sh = load_json(rd / "shots.json")
    lay = load_json(job.path / "layout.json")
    plan_path = Path(plan_path) if plan_path else rd / "plan.json"
    plan = load_json(plan_path, {}) if plan_path.exists() else {}
    if style.get("popups") and not plan:
        log(f"  [{reel_id}] no plan.json: rendering without pop-ups")
    proj = rd / f"hf_{style_name}"
    proj.mkdir(exist_ok=True)
    shutil.copyfile(rd / "cut" / "clip.mp4", proj / "clip.mp4")
    log(f"  [{reel_id}] timing captions")
    source = load_json(job.path / "words_source.json", [])
    words = _timeline_words(_shot_words(job.work, source, sh, rd / "words_shots.json"), meta, sh)
    save_json(rd / "words.json", words)

    doc, sfx, warns = compose.build(words, meta["duration"], lay, style, plan, video_src="clip.mp4")
    if style.get("sfx") and style["transition"] == "swipe":
        sfx += [{"t": round(t - 0.03, 3), "f": "05-whoosh-fast.mp3", "db": -22} for t in meta["swipes"]]
        sfx.sort(key=lambda s: s["t"])
    compose.write_project(proj, doc)
    save_json(proj / "sfx.json", sfx)
    ok, msg = hf.check(proj)
    if not ok:
        warns.append("HyperFrames check reported problems (see check.txt)")
    (proj / "check.txt").write_text(msg, encoding="utf-8")
    log(f"  [{reel_id}] rendering graphics (the slow part)")
    hf.render(proj, proj / "render.mp4", workers=workers)
    final = rd / f"{reel_id} - {style_name}.mp4"
    log(f"  [{reel_id}] mixing sound")
    voice = mix.VOICE_LIGHT if meta.get("voice_cleanup") == "deepfilternet" else mix.VOICE
    mix.mix(proj / "render.mp4", final, meta["duration"], style, sfx, voice=voice)
    lufs = mix.loudness(final)
    flags = lint.check({"spoken": " ".join(w["text"] for w in words),
                        "on_screen": lint.plan_text(plan) if style.get("popups") else ""})
    report = {"reel": reel_id, "style": style_name, "file": str(final), "duration": meta["duration"],
              "loudness_lufs": lufs, "swipes": meta["swipes"], "warnings": warns, "compliance_flags": flags,
              "render_minutes": round((time.time() - t_start) / 60, 1)}
    save_json(rd / f"report_{style_name}.json", report)
    job.mark("graphics", "done", reel=reel_id, plan=str(plan_path) if plan else None)
    job.mark("finish", "hold" if flags else "done", reel=reel_id, file=str(final), style=style_name,
             warnings=warns, compliance_flags=flags)
    return report


def clean(job: Job):
    """Delete the big intermediate render folders; keeps transcripts, plans, cuts and finals."""
    for rd in (job.path / "reels").glob("*"):
        for p in rd.glob("hf_*"):
            shutil.rmtree(p, ignore_errors=True)

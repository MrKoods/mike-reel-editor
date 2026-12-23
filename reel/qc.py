"""Step 7, qc: machine checks on a finished reel before a person sees it.

HOLD (must fix): compliance words, wrong frame size, loudness far off, black frames, a held finish step.
Warnings (look, then decide): length outside 15-90 s, long silences, render warnings.
Also writes a contact sheet (10 stills) so a quick look shows framing, captions and graphics.
"""
import re
import subprocess
from pathlib import Path

from . import lint, media, mix
from .config import OUT_H, OUT_W
from .studio import Job, here, load_json, save_json


def _detect(path, filt, key):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-vf" if "black" in filt else "-af", filt,
                        "-f", "null", "-"], capture_output=True, text=True)
    return [float(x) for x in re.findall(key + r":\s*([0-9.]+)", r.stderr)]


def black_frames(path, min_dur=0.25):
    return _detect(path, f"blackdetect=d={min_dur}:pix_th=0.10", "black_duration")


def silences(path, min_dur=1.2):
    return _detect(path, f"silencedetect=n=-40dB:d={min_dur}", "silence_duration")


def contact_sheet(path, out, n=10):
    dur = media.duration(path)
    step = max(dur / n, 0.1)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-vf",
                    f"fps=1/{step:.3f},scale=216:384,tile=5x2:padding=6:color=white", "-frames:v", "1", str(out)],
                   check=True)
    return out


def check_file(path, compliance_flags=(), finish_warnings=(), caption=None):
    hold, warn = [], []
    w, h = media.video_size(path)
    if (w, h) != (OUT_W, OUT_H):
        hold.append(f"frame is {w}x{h}, should be {OUT_W}x{OUT_H}")
    dur = media.duration(path)
    if dur < 15 or dur > 90:
        warn.append(f"length {dur:.1f} s (aim for 15-90 s)")
    lufs = mix.loudness(path)
    if lufs is None or abs(lufs + 14) > 2:
        hold.append(f"loudness {lufs} LUFS (should be about -14)")
    bl = black_frames(path)
    if bl:
        hold.append(f"{len(bl)} black stretch(es), longest {max(bl):.2f} s")
    si = silences(path)
    if si:
        warn.append(f"{len(si)} silence(s) over 1.2 s, longest {max(si):.1f} s: fine only if the script asks for a pause")
    for f in compliance_flags:
        hold.append(f"compliance ({f['where']}): \"{f['text']}\" - {f['why']}")
    warn += list(finish_warnings)
    if caption is not None:
        for f in lint.check({"caption": caption}):
            hold.append(f"caption: \"{f['text']}\" - {f['why']}")
    return {"file": str(path), "duration": round(dur, 2), "loudness_lufs": lufs, "size": f"{w}x{h}",
            "hold": hold, "warnings": warn, "status": "HOLD" if hold else "PASS"}


def run(job: Job, reel_id, style_name):
    rd = job.reel_dir(reel_id)
    rep = load_json(rd / f"report_{style_name}.json")
    if not rep:
        raise FileNotFoundError(f"no finished {style_name} reel for {reel_id}: run finish first")
    cap = rd / "caption.txt"
    final = here(rep["file"], rd)
    res = check_file(final, rep.get("compliance_flags", []), rep.get("warnings", []),
                     cap.read_text(encoding="utf-8") if cap.exists() else None)
    sheet = contact_sheet(final, rd / f"{reel_id} - contact sheet.jpg")
    res["contact_sheet"] = str(sheet)
    save_json(rd / "qc.json", res)
    job.mark("qc", "done" if res["status"] == "PASS" else "hold", reel=reel_id, hold=res["hold"],
             warnings=res["warnings"])
    return res

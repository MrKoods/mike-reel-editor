"""Assemble shots with quick swipe (or hard) transitions. No dead air after a swipe.

Shot i plays from a to ve (picture and sound; the sound fades just after sp_end), then the picture
pushes left to shot i+1 over `swipe` seconds while both frames hold still. Shot i+1 starts on its first
word. Frames are streamed through ffmpeg, so long phone clips never sit in memory.
"""
import json
import os
from pathlib import Path
import subprocess

import numpy as np

from .config import FPS, OUT_H, OUT_W


def _decode(src, start, n_frames):
    """Yield n_frames BGR frames of the output size starting at `start`."""
    vf = f"fps={FPS},scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase:flags=lanczos,crop={OUT_W}:{OUT_H}"
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-i", str(src), "-an", "-vf", vf,
                          "-frames:v", str(n_frames), "-pix_fmt", "bgr24", "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE)
    size = OUT_W * OUT_H * 3
    last = None
    for _ in range(n_frames):
        buf = p.stdout.read(size)
        if len(buf) < size:
            break
        last = np.frombuffer(buf, dtype=np.uint8).reshape(OUT_H, OUT_W, 3)
        yield last
    p.stdout.close()
    p.wait()


def _first_frame(src, t):
    for f in _decode(src, t, 1):
        return f
    raise RuntimeError(f"could not read a frame at {t:.2f}s")


def render(src, shots, out_video, out_audio, grade, transition="swipe", swipe=0.20):
    """shots: [{a, ve, sp_end}]. Returns timeline meta (shot starts, swipes, speech windows)."""
    sw = swipe if transition == "swipe" else 0.0
    segs, t = [], 0.0
    for i, s in enumerate(shots):
        last = i == len(shots) - 1
        body = s["ve"] - s["a"]
        segs.append(dict(s, t0=t, body=body, swipe_at=None if last or sw == 0 else t + body))
        t += body + (0 if last else sw)
    total = t
    tmp = str(out_video) + ".tmp.mp4"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OUT_W}x{OUT_H}",
                            "-r", str(FPS), "-i", "-", "-vf", grade or "null", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "16", "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
    written = 0
    for i, sg in enumerate(segs):
        target = int(round((sg["t0"] + sg["body"]) * FPS))
        need = max(0, target - written)
        last_frame = None
        for f in _decode(src, sg["a"], need):
            enc.stdin.write(f.tobytes())
            last_frame = f
            written += 1
        while written < target and last_frame is not None:   # source ended early: hold
            enc.stdin.write(last_frame.tobytes())
            written += 1
        if sg["swipe_at"] is not None:
            b_img = _first_frame(src, segs[i + 1]["a"])
            a_img = last_frame if last_frame is not None else b_img
            end = int(round((sg["swipe_at"] + sw) * FPS))
            n = max(1, end - written)
            for k in range(n):
                p = (k + 1) / n
                p = 1 - (1 - p) ** 3
                dx = int(round(p * OUT_W))
                img = np.empty_like(a_img)
                img[:, : OUT_W - dx] = a_img[:, dx:]
                img[:, OUT_W - dx:] = b_img[:, :dx]
                enc.stdin.write(img.tobytes())
                written += 1
    enc.stdin.close()
    if enc.wait() != 0:
        raise RuntimeError("video encode failed")
    os.replace(tmp, out_video)

    parts = []
    for i, sg in enumerate(segs):
        last = i == len(segs) - 1
        seg_len = sg["body"] + (0 if last else sw)
        keep = min(sg["sp_end"] + 0.06, sg["ve"]) - sg["a"]
        af = (f"afade=t=in:st=0:d=0.02,afade=t=out:st={max(0, keep - 0.05):.3f}:d=0.05,"
              f"apad=pad_dur={max(0.001, seg_len - keep):.3f}")
        p = f"{out_audio}.p{i}.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{sg['a']:.3f}", "-i", str(src), "-t", f"{keep:.3f}", "-vn",
                        "-ac", "2", "-ar", "48000", "-af", af, "-t", f"{seg_len:.3f}", p], check=True)
        parts.append(p)
    lst = f"{out_audio}.list"
    with open(lst, "w", encoding="utf-8") as fh:
        fh.write("\n".join(f"file '{Path(p).resolve().as_posix()}'" for p in parts))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", str(out_audio)], check=True)
    for p in parts + [lst]:
        os.remove(p)
    return {"duration": round(total, 3), "shot_starts": [round(s["t0"], 3) for s in segs],
            "swipes": [round(s["swipe_at"], 3) for s in segs if s["swipe_at"] is not None],
            "speech_windows": [[round(s["t0"], 3), round(s["t0"] + s["sp_end"] - s["a"], 3)] for s in segs]}


def mux(video, audio, out):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(audio), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)], check=True)

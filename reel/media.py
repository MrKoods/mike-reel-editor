"""FFmpeg helpers: probe, working copy, raw audio."""
import json
import os
import subprocess
from pathlib import Path

import numpy as np

from .config import FPS, SR


def run(cmd):
    subprocess.run(cmd, check=True)


def probe(path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def duration(path) -> float:
    return float(probe(path)["format"]["duration"])


def video_size(path):
    """Display width and height (rotation applied)."""
    for s in probe(path)["streams"]:
        if s.get("codec_type") == "video":
            w, h = int(s["width"]), int(s["height"])
            rot = 0
            for sd in s.get("side_data_list", []) or []:
                if "rotation" in sd:
                    rot = int(sd["rotation"])
            if "tags" in s and "rotate" in s["tags"]:
                rot = int(s["tags"]["rotate"])
            return (h, w) if abs(rot) % 180 == 90 else (w, h)
    raise ValueError(f"no video stream in {path}")


HDR_TRANSFERS = {"arib-std-b67", "smpte2084"}     # HLG (iPhone default) and PQ
TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv,")


def is_hdr(path):
    for s in probe(path)["streams"]:
        if s.get("codec_type") == "video":
            return s.get("color_transfer") in HDR_TRANSFERS
    return False


def has_filter(name):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return any(line.split()[1:2] == [name] for line in out.splitlines() if line.strip())


def make_working_copy(src, dst):
    """Constant 30 fps, no B-frames, 48 kHz audio, standard (SDR) colour: every later step can seek exactly.
    iPhone clips are HDR by default and look washed out on Reels unless tone-mapped. Returns notes."""
    dst = Path(dst)
    tmp = dst.with_name(dst.stem + ".tmp" + dst.suffix)
    notes, vf = [], f"fps={FPS},format=yuv420p"
    if is_hdr(src):
        if has_filter("zscale"):
            vf = TONEMAP + vf
            notes.append("HDR clip: converted to standard colour")
        else:
            notes.append("HDR clip, but this ffmpeg has no zscale filter: colours may look washed out. "
                         "Install a full ffmpeg build (on Windows: the gyan.dev 'full' build)")
    run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", vf,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-bf", "0", "-color_primaries", "bt709",
         "-color_trc", "bt709", "-colorspace", "bt709",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(tmp)])
    os.replace(tmp, dst)
    return notes


def pcm(path, start=None, length=None, sr=SR) -> np.ndarray:
    """Mono float32 audio, optionally a window of it."""
    cmd = ["ffmpeg", "-v", "error"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(path)]
    if length is not None:
        cmd += ["-t", f"{length:.3f}"]
    cmd += ["-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0

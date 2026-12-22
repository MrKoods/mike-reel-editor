"""Where graphics may go: below the lowest point Mike's face reaches, above the platform buttons.

Measured with OpenCV's face detector on a frame every half second, so it works whatever shirt Mike
wears. Positions are in the 1080x1920 output frame.
"""
import subprocess

import numpy as np

from .config import FACE_CASCADE, OUT_H, OUT_W

GAP_BELOW_FACE = 160     # px between the face box's lowest point and the first graphic
MIN_TOP, MAX_TOP = 1000, 1060
CAPTION_OFFSET = 196     # captions sit this far below the graphics' top
SAFE_BOTTOM = 1248       # Instagram/TikTok caption text starts below this


def measure(path):
    import cv2
    cc = cv2.CascadeClassifier(str(FACE_CASCADE))
    if cc.empty():
        raise FileNotFoundError(f"Face model missing at {FACE_CASCADE}. Run: python -m reel setup")
    w, h = 270, 480
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf",
                          f"fps=2,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, h, w)
    bottoms = []
    for g in frames:
        fs = cc.detectMultiScale(g, 1.1, 5, minSize=(w // 6, w // 6))
        if len(fs):
            x, y, fw, fh = max(fs, key=lambda r: r[2] * r[3])
            bottoms.append((y + fh) / h)
    found = len(bottoms) / max(1, len(frames))
    low = float(np.percentile(bottoms, 95)) * OUT_H if bottoms else None
    top = MIN_TOP if low is None else int(min(MAX_TOP, max(MIN_TOP, low + GAP_BELOW_FACE)))
    notes = []
    if low is None or found < 0.5:
        notes.append("Face found in under half the frames: check graphics placement by eye")
    elif low + GAP_BELOW_FACE > MAX_TOP:
        notes.append("Mike's face sits low in the frame: graphics may touch his chin; film with the phone a little lower")
    return {"face_low_px": None if low is None else round(low), "face_found": round(found, 2),
            "graphics_top": top, "hook_top": top - 70, "caption_top": top + CAPTION_OFFSET, "notes": notes}

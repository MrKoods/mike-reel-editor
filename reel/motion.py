"""Find the moments Mike reaches for the phone (to stop the recording) so cuts land before them.

Two signals from a small grayscale copy of the clip:
- lean: the head-and-shoulders area (top 60%) moves away from his usual pose (the median frame).
  Hand gestures at chest height barely move this; a lean toward the phone moves it a lot.
- reach: frame-to-frame movement in the lower 40%. A reach usually starts with the hand there a few
  tenths of a second before the lean, so each lean is extended back through the continuous hand
  movement that leads into it. A gesture that settles before the lean does not count.
"""
import subprocess

import numpy as np

from .config import FPS

W, H = 90, 160
UPPER = 0.60          # top 60% of the frame: head and shoulders
HI, LO = 2.2, 1.5     # x median lean score: a lean / still part of one
REACH = 2.5           # x median lower-frame movement: the hand is moving


def pose_scores(path):
    """(lean score per frame, lower-frame movement per frame)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"fps={FPS},scale={W}:{H},format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, dtype=np.uint8).reshape(-1, H, W).astype(np.float32)
    rows = int(H * UPPER)
    ref = np.median(fr, axis=0)
    lean = np.abs(fr[:, :rows] - ref[:rows]).mean(axis=(1, 2))
    low = fr[:, rows:]
    move = np.r_[0.0, np.abs(np.diff(low, axis=0)).mean(axis=(1, 2))] if len(fr) > 1 else np.zeros(len(fr))
    return lean, move


def moving_mask(scores):
    """True where Mike is leaning or reaching."""
    lean, move = scores if isinstance(scores, tuple) else (scores, None)
    base = float(np.median(lean)) or 1e-6
    mbase = (float(np.median(move)) or 1e-6) if move is not None else None
    mask = np.zeros(len(lean), bool)
    for i in np.nonzero(lean > base * HI)[0]:
        if mask[i]:
            continue
        j = i
        while j > 0 and lean[j - 1] > base * LO:
            j -= 1
        if move is not None:
            while j > 0 and move[j - 1] > mbase * REACH:
                j -= 1
        k = i
        while k < len(lean) - 1 and lean[k + 1] > base * LO:
            k += 1
        mask[j:k + 1] = True
    return mask


def first_motion(mask, t, fps=FPS):
    """Time of the first moving frame at or after t, or None."""
    i = max(0, int(t * fps))
    idx = np.nonzero(mask[i:])[0]
    return None if not len(idx) else (i + int(idx[0])) / fps


def moving_at(mask, t, fps=FPS):
    i = int(round(t * fps))
    return bool(mask[min(max(i, 0), len(mask) - 1)]) if len(mask) else False

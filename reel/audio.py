"""Where speech actually starts and stops, measured from the sound.

Speech islands are found with a high threshold (so a hand rustle never counts as talking), then each
edge is walked outward with a lower threshold to keep soft word endings such as a quiet "it".
"""
import numpy as np

from .config import FRAME, SR

HI_DB = 18.0      # above the noise floor: certainly speech
LO_DB = 12.0      # above the noise floor: still part of a word's edge
EDGE_REACH = 0.20 # seconds an edge may be walked outward


def frame_levels(a: np.ndarray, sr: int = SR):
    """Peak RMS per 10 ms frame, and the noise floor."""
    win = int(0.01 * sr)
    rms = np.sqrt(np.convolve(a ** 2, np.ones(win) / win, mode="same"))
    hop = int(FRAME * sr)
    n = len(rms) // hop
    lv = rms[: n * hop].reshape(n, hop).max(axis=1) if n else np.zeros(0)
    pos = lv[lv > 0]
    floor = float(np.percentile(pos, 10)) if len(pos) else 1e-4
    return lv, max(floor, 1e-4)


def speech_islands(a: np.ndarray, words, min_gap: float, sr: int = SR, min_len: float = 0.12):
    """[(start, end)] of speech, merged across gaps shorter than min_gap, each holding a transcribed word."""
    lv, floor = frame_levels(a, sr)
    if not len(lv):
        return []
    hi = lv > floor * 10 ** (HI_DB / 20)
    lo = lv > floor * 10 ** (LO_DB / 20)
    runs, i, n = [], 0, len(hi)
    while i < n:
        if hi[i]:
            j = i
            while j + 1 < n and hi[j + 1]:
                j += 1
            runs.append([i, j])
            i = j + 1
        else:
            i += 1
    gap_f = int(round(min_gap / FRAME))
    merged = []
    for r in runs:
        if merged and r[0] - merged[-1][1] - 1 < gap_f:
            merged[-1][1] = r[1]
        else:
            merged.append(list(r))
    reach = int(round(EDGE_REACH / FRAME))
    out = []
    for s, e in merged:
        k = s
        while k - 1 >= 0 and s - (k - 1) <= reach and lo[k - 1]:
            k -= 1
        m = e
        while m + 1 < n and (m + 1) - e <= reach and lo[m + 1]:
            m += 1
        t0, t1 = k * FRAME, (m + 1) * FRAME
        if t1 - t0 < min_len:
            continue
        if not any(t0 - 0.3 <= w["start"] <= t1 + 0.3 for w in words):
            continue
        out.append((t0, t1))
    # A soft word ("Hey", "So") can sit below the loudness threshold. Every transcribed word counts as speech
    # too, so no word ever falls outside an island (and no cut can clip one).
    spans = sorted(out + [(float(w["start"]), float(w["end"])) for w in words if w["end"] > w["start"]])
    joined = []
    for s, e in spans:
        if joined and s - joined[-1][1] < min_gap:
            joined[-1][1] = max(joined[-1][1], e)
        else:
            joined.append([s, e])
    return [(round(s, 3), round(e, 3)) for s, e in joined]

"""Turn speech islands + lean detection into shots: where each clip starts and where its picture stops.

Rules (tuned on the approved work-coverage reel, 16 Dec 2026):
- A pause of CUT_GAP or more between speech becomes a cut; shorter pauses stay as natural speech.
- Each shot starts HEAD before its first sound, so the next line begins the moment the swipe lands.
- After the last word the picture holds for a short beat (BEAT), but always stops MARGIN before
  Mike starts leaning toward the phone.
"""
from .motion import first_motion, moving_at

CUT_GAP = 0.70
HEAD = 0.08
BEAT = 0.45
MARGIN = 0.15
TAIL = 0.05       # sound kept after the last loud frame
MIN_BEAT = 0.05


def plan_shots(islands, mask, duration, fps=30):
    """[{a, ve, sp_end, notes}] in source seconds."""
    shots = []
    for i, (s, e) in enumerate(islands):
        notes = []
        a = max(0.0, s - HEAD)
        if moving_at(mask, a, fps):
            # still settling back from the phone: start at the last moment before speech instead
            a = max(0.0, s - 0.03)
            if moving_at(mask, a, fps):
                notes.append("Mike is still moving as this shot starts")
        last = i == len(islands) - 1
        nxt = islands[i + 1][0] if not last else duration
        onset = first_motion(mask, max(0.0, e - 0.2), fps)
        stop = e + BEAT if not last else e + 0.10
        if onset is not None:
            stop = min(stop, onset - MARGIN)
        lo = e + MIN_BEAT
        if stop < lo:
            if lo - stop > 0.04:
                notes.append("Mike starts moving before his last word ends")
            stop = lo
        stop = min(stop, nxt - HEAD if not last else duration)
        shots.append({"a": round(a, 3), "ve": round(stop, 3), "sp_end": round(min(e + TAIL, stop), 3), "notes": notes})
    return shots

"""Word-level transcript with NVIDIA Parakeet TDT (sherpa-onnx), fully local and free.

Parakeet's word end times run long before a pause, so every word is trimmed to where its sound stops.
Shot boundaries never rely on these times alone: audio.py finds them from the sound itself.
"""
import numpy as np

from .config import PARAKEET, SR

_RECOGNIZER = None


def _recognizer():
    global _RECOGNIZER
    if _RECOGNIZER is None:
        import sherpa_onnx
        if not (PARAKEET / "tokens.txt").exists():
            raise FileNotFoundError(f"Speech model missing at {PARAKEET}. Run: python -m reel setup")
        d = PARAKEET.as_posix() + "/"
        _RECOGNIZER = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=d + "encoder.int8.onnx", decoder=d + "decoder.int8.onnx", joiner=d + "joiner.int8.onnx",
            tokens=d + "tokens.txt", model_type="nemo_transducer", num_threads=2)
    return _RECOGNIZER


def words_from_pcm(a: np.ndarray, sr: int = SR):
    """[{text, start, end}] in seconds from mono float32 audio."""
    n = len(a)
    if n == 0:
        return []
    win = int(0.02 * sr)
    rms = np.sqrt(np.convolve(a ** 2, np.ones(win) / win, mode="same"))
    # Split long audio at quiet points every ~20 s so the model stays accurate.
    cuts, pos = [0], 0
    while n - pos > 25 * sr:
        lo, hi = pos + 15 * sr, pos + 22 * sr
        pos = lo + int(np.argmin(rms[lo:hi]))
        cuts.append(pos)
    cuts.append(n)
    rec, out = _recognizer(), []
    for c0, c1 in zip(cuts, cuts[1:]):
        s = rec.create_stream()
        s.accept_waveform(sr, a[c0:c1])
        rec.decode_stream(s)
        res, off, cur = s.result, c0 / sr, None
        toks, ts = list(res.tokens), list(res.timestamps)
        durs = list(getattr(res, "durations", []) or [0.08] * len(toks))
        for t, st, du in zip(toks, ts, durs):
            if t.startswith("\u2581") or t.startswith(" ") or cur is None:
                if cur:
                    out.append(cur)
                cur = {"text": t.lstrip("\u2581 "), "start": st + off, "end": st + off + max(du, 0.04)}
            else:
                cur["text"] += t
                cur["end"] = st + off + max(du, 0.04)
        if cur:
            out.append(cur)
    for w in out:
        s0, s1 = int(w["start"] * sr), int(w["end"] * sr)
        seg = rms[s0:s1]
        if len(seg):
            thr = max(0.02, 0.15 * float(seg.max()))
            loud = np.nonzero(seg > thr)[0]
            if len(loud):
                w["end"] = max(w["start"] + 0.06, (s0 + loud[-1] + win) / sr)
    return [{"text": w["text"], "start": round(float(w["start"]), 3), "end": round(float(w["end"]), 3)}
            for w in out if w["text"]]

"""Optional voice cleanup with DeepFilterNet (free, open source, runs on CPU).

Off by default: the ffmpeg denoiser in mix.py already works. Turn it on with "voice_cleanup": "deepfilternet"
in studio.json after `pip install -r requirements-optional.txt`. If anything fails, the reel still renders
with the ffmpeg denoiser and the step records why.
"""
import os
from pathlib import Path

from .studio import load_json
from .config import SETTINGS


def wanted():
    return (load_json(SETTINGS, {}) or {}).get("voice_cleanup", "ffmpeg") == "deepfilternet"


def voice(wav_path):
    """Clean the voice track in place. Returns "deepfilternet", or "ffmpeg" when skipped or failed."""
    if not wanted():
        return "ffmpeg"
    try:
        from df.enhance import enhance, init_df, load_audio, save_audio
        model, state, _ = init_df()
        audio, _ = load_audio(str(wav_path), sr=state.sr())
        clean = enhance(model, state, audio)
        tmp = Path(str(wav_path) + ".df.wav")
        save_audio(str(tmp), clean, state.sr())
        os.replace(tmp, wav_path)
        return "deepfilternet"
    except Exception as e:   # never block a reel on the optional cleaner
        print(f"  DeepFilterNet skipped ({e}); using the ffmpeg denoiser")
        return "ffmpeg"

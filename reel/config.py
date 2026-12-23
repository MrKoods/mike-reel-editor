"""Paths and fixed settings for the reel editor. Machine-specific paths live in studio.json (not in git).

Two folders on Nick's PC:
  code    this repo (Documents\Git\mike-reel-editor): the editor itself, in GitHub
  studio  studio.json "studio" (Documents\Mike Reels Studio): the work. Open Dashboard.cmd, START HERE.txt,
          Clips\<date>_<clip>\ (one folder per raw clip, its reels inside), preferred-takes.json,
          tracker-updates.csv. Not in git.
The synced Drive folder (studio.json "drive_root") holds the hand-offs: 1 Inbox ... 4 Posted, Raw Archive.
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent           # repo root
MODELS = Path(os.environ.get("REEL_MODELS", ROOT / "models"))
PARAKEET = MODELS / "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
FACE_CASCADE = MODELS / "haarcascade_frontalface_default.xml"
ASSETS = ROOT / "assets"
STYLES = ROOT / "brand" / "styles"
RULES = ROOT / "rules" / "compliance.json"
EDITING_RULES = ROOT / "rules" / "editing-rules.md"
LIBRARY = ROOT / "library" / "scripts.json"
SETTINGS = ROOT / "studio.json"
DEFAULT_STUDIO = Path.home() / "Documents" / "Mike Reels Studio"
CLIPS = "Clips"


def _folders():
    """(studio, jobs). REEL_JOBS (tests, trial runs) wins; then studio.json "studio"; else the old jobs/ in the repo."""
    if os.environ.get("REEL_JOBS"):
        jobs = Path(os.environ["REEL_JOBS"])
        return Path(os.environ.get("REEL_STUDIO", jobs)), jobs
    try:
        studio = json.loads(SETTINGS.read_text(encoding="utf-8")).get("studio")
    except (OSError, ValueError):
        studio = None
    if studio:
        return Path(studio), Path(studio) / CLIPS
    return ROOT / "jobs", ROOT / "jobs"


STUDIO, JOBS = _folders()
HYPERFRAMES = os.environ.get("REEL_HYPERFRAMES", "hyperframes@0.10.43")

OUT_W, OUT_H, FPS = 1080, 1920, 30
SR = 16000            # analysis sample rate
FRAME = 0.01          # analysis hop, seconds
VIDEO_EXTS = {".mov", ".mp4", ".m4v"}

# Drive folders under the synced "Mike Reels" folder. 1 Inbox already exists; setup creates the rest.
DRIVE_FOLDERS = {
    "inbox": "1 Inbox",
    "review": "2 For Review",
    "approved": "3 Approved",
    "posted": "4 Posted",
    "raw_archive": "Raw Archive",
    "assets": "Assets",
}

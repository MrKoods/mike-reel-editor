"""Paths and fixed settings for the reel editor. Machine-specific paths live in studio.json (not in git)."""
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
JOBS = Path(os.environ.get("REEL_JOBS", ROOT / "jobs"))
SETTINGS = ROOT / "studio.json"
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

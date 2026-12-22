"""One-time setup, the same on Windows, Mac and Linux: check tools, download models, write studio.json,
create the Drive folders. Safe to run again: it skips anything already done.
"""
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

from .config import DRIVE_FOLDERS, FACE_CASCADE, HYPERFRAMES, MODELS, PARAKEET, SETTINGS
from .studio import load_json, save_json

PARAKEET_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
                "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2")
FACE_URL = "https://raw.githubusercontent.com/opencv/opencv/4.x/data/haarcascades/haarcascade_frontalface_default.xml"


def _version(cmd):
    exe = shutil.which(cmd[0])
    if not exe:
        return None
    try:
        r = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, timeout=60)
        return (r.stdout or r.stderr).strip().splitlines()[0]
    except Exception:
        return None


def doctor():
    """[(name, ok, detail)] for everything the editor needs."""
    from . import media
    rows = []
    py = sys.version_info
    rows.append(("Python 3.10+", py >= (3, 10), sys.version.split()[0]))
    for name, cmd in (("ffmpeg", ["ffmpeg", "-version"]), ("ffprobe", ["ffprobe", "-version"])):
        v = _version(cmd)
        rows.append((name, v is not None, v or "not found: install ffmpeg (Windows: winget install Gyan.FFmpeg)"))
    if shutil.which("ffmpeg"):
        z = media.has_filter("zscale")
        rows.append(("ffmpeg zscale (iPhone HDR)", z, "ok" if z else "missing: HDR clips may look washed out"))
    nv = _version(["node", "--version"])
    ok = bool(nv) and int(nv.lstrip("v").split(".")[0]) >= 22
    rows.append(("Node.js 22+", ok, nv or "not found: install from nodejs.org"))
    for mod, label in (("numpy", "numpy"), ("cv2", "opencv"), ("sherpa_onnx", "sherpa-onnx")):
        try:
            __import__(mod)
            rows.append((label, True, "ok"))
        except ImportError:
            rows.append((label, False, "pip install -r requirements.txt"))
    rows.append(("speech model", (PARAKEET / "tokens.txt").exists(), str(PARAKEET)))
    rows.append(("face model", FACE_CASCADE.exists(), str(FACE_CASCADE)))
    s = load_json(SETTINGS)
    if s:
        inbox = Path(s["drive_root"]) / DRIVE_FOLDERS["inbox"]
        rows.append(("Drive inbox", inbox.exists(), str(inbox)))
    else:
        rows.append(("studio.json", False, "run: python -m reel setup --drive \"<path to Mike Reels>\""))
    return rows


def _download(url, dest, log):
    log(f"  downloading {dest.name} ...")
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url) as r, open(tmp, "wb") as fh:
        shutil.copyfileobj(r, fh, length=1 << 20)
    tmp.replace(dest)


def models(log=print):
    MODELS.mkdir(parents=True, exist_ok=True)
    if not (PARAKEET / "tokens.txt").exists():
        arc = MODELS / "parakeet.tar.bz2"
        _download(PARAKEET_URL, arc, log)
        log("  unpacking speech model ...")
        with tarfile.open(arc, "r:bz2") as t:
            t.extractall(MODELS, filter="data") if sys.version_info >= (3, 12) else t.extractall(MODELS)
        arc.unlink()
    if not FACE_CASCADE.exists():
        _download(FACE_URL, FACE_CASCADE, log)


def settings(drive_root=None, log=print):
    s = load_json(SETTINGS, {}) or {}
    if drive_root:
        s["drive_root"] = str(Path(drive_root).expanduser())
    if not s.get("drive_root"):
        raise SystemExit("Tell setup where the synced Mike Reels folder is: python -m reel setup --drive \"G:\\My Drive\\...\\Mike Reels\"")
    s.setdefault("default_style", "editor")
    s.setdefault("voice_cleanup", "ffmpeg")
    save_json(SETTINGS, s)
    root = Path(s["drive_root"])
    if not root.exists():
        raise SystemExit(f"Not found: {root}. Check Google Drive for Desktop is running and syncing Mike Reels.")
    for key, name in DRIVE_FOLDERS.items():
        p = root / name
        if not p.exists():
            p.mkdir()
            log(f"  created Drive folder: {name}")
    return s


def hyperframes(log=print):
    npx = shutil.which("npx")
    if not npx:
        return False
    log("  fetching HyperFrames (first time takes a minute) ...")
    r = subprocess.run([npx, "--yes", HYPERFRAMES, "--version"], capture_output=True, text=True)
    return r.returncode == 0


def run(drive_root=None, log=print):
    log("1/3 settings and Drive folders")
    settings(drive_root, log)
    log("2/3 models")
    models(log)
    log("3/3 HyperFrames")
    hyperframes(log)
    return doctor()

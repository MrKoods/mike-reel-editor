"""Settings (studio.json) and job state (Clips/<job>/job.json in the studio folder).

One job = one raw clip. A clip can hold one or more reels (several scripts, or retakes of one), so each
reel gets its own folder under Clips/<job>/reels/<reel id>/. job.json records every step's status, so the
agent can stop at any point and pick up where it left off.
"""
import json
import time
from pathlib import Path

from .config import DRIVE_FOLDERS, JOBS, SETTINGS, STUDIO

CLIP_STEPS = ["intake", "log", "select"]
REEL_STEPS = ["assemble", "graphics", "finish", "qc", "deliver"]


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def load_json(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def save_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)


def here(path, folder):
    """A file path saved in a report, found again if the studio folder has moved since: same name in folder."""
    if not path:
        return None
    p = Path(path)
    return p if p.exists() else Path(folder) / p.name


# ---------- settings ----------

def settings():
    s = load_json(SETTINGS)
    if not s:
        raise FileNotFoundError(f"{SETTINGS.name} is missing. Run: python -m reel setup --drive \"<path to Mike Reels>\"")
    return s


def drive(name):
    """Path of one of the Drive folders (inbox, review, approved, posted, raw_archive, assets)."""
    root = Path(settings()["drive_root"])
    return root / DRIVE_FOLDERS[name]


# ---------- jobs ----------

class Job:
    def __init__(self, path):
        self.path = Path(path)
        self.file = self.path / "job.json"
        self.data = load_json(self.file, {})

    @classmethod
    def find(cls, name):
        """A job by folder name, or by the raw clip's name (IMG_2786 or IMG_2786.MOV)."""
        p = JOBS / name
        if (p / "job.json").exists():
            return cls(p)
        stem = Path(name).stem.lower()
        for j in all_jobs():
            if Path(j.data.get("source", {}).get("name", "")).stem.lower() == stem:
                return j
        raise FileNotFoundError(f"no job called {name!r}. Jobs: {', '.join(j.path.name for j in all_jobs()) or 'none'}")

    @property
    def name(self):
        return self.path.name

    @property
    def work(self):
        return self.path / "work.mp4"

    def reel_dir(self, reel_id):
        return self.path / "reels" / reel_id

    def save(self):
        save_json(self.file, self.data)

    def mark(self, step, status, reel=None, **info):
        """status: done | hold | error | waiting (for a person)."""
        entry = {"status": status, "at": now(), **info}
        if reel:
            self.data.setdefault("reels", {}).setdefault(reel, {}).setdefault("steps", {})[step] = entry
        else:
            self.data.setdefault("steps", {})[step] = entry
        self.save()

    def status(self, step, reel=None):
        if reel:
            return self.data.get("reels", {}).get(reel, {}).get("steps", {}).get(step, {}).get("status")
        return self.data.get("steps", {}).get(step, {}).get("status")

    def reels(self):
        return list(self.data.get("reels", {}).keys())

    def next_step(self):
        """(step, reel) for the first step that isn't done, or (None, None) when everything is delivered."""
        for s in CLIP_STEPS:
            if self.status(s) != "done":
                return s, None
        for r in self.reels():
            for s in REEL_STEPS:
                if self.status(s, r) != "done":
                    return s, r
        return None, None


def all_jobs():
    if not JOBS.exists():
        return []
    return [Job(p) for p in sorted(JOBS.iterdir()) if (p / "job.json").exists()]

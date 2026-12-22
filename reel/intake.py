"""Step 1, intake: new clips in the Drive Inbox become jobs.

For each video in 1 Inbox that has no job yet: make jobs/<date>_<clip>/, write a working copy (30 fps,
standard colour), then move the original to Raw Archive. Originals are never edited or deleted.
"""
import shutil
import time
from pathlib import Path

from . import media
from .config import JOBS, VIDEO_EXTS
from .studio import Job, all_jobs, drive


def _known_sources():
    return {(j.data.get("source", {}).get("name", "").lower(), j.data.get("source", {}).get("bytes"))
            for j in all_jobs()}


def find_new(inbox=None):
    inbox = Path(inbox) if inbox else drive("inbox")
    if not inbox.exists():
        raise FileNotFoundError(f"Inbox folder not found: {inbox}")
    known = _known_sources()
    return [p for p in sorted(inbox.iterdir())
            if p.is_file() and p.suffix.lower() in VIDEO_EXTS and (p.name.lower(), p.stat().st_size) not in known]


def ingest(clip, archive=True, archive_dir=None, log=print):
    clip = Path(clip)
    made = time.strftime("%Y-%m-%d", time.localtime(clip.stat().st_mtime))
    job = Job(JOBS / f"{made}_{clip.stem}")
    job.path.mkdir(parents=True, exist_ok=True)
    job.data.update({"job": job.name, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                     "source": {"name": clip.name, "bytes": clip.stat().st_size, "inbox_path": str(clip)}})
    job.save()
    log(f"  {clip.name}: working copy")
    dur = media.duration(clip)
    notes = media.make_working_copy(clip, job.work)
    if archive:
        dest_dir = Path(archive_dir) if archive_dir else drive("raw_archive")
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / clip.name
        if dest.exists():
            dest = dest_dir / f"{clip.stem}_{int(time.time())}{clip.suffix}"
        shutil.move(str(clip), str(dest))
        job.data["source"]["archived_path"] = str(dest)
    job.mark("intake", "done", duration=round(dur, 2), notes=notes)
    return job


def run(inbox=None, archive=True, log=print):
    new = find_new(inbox)
    if not new:
        log("Inbox: no new clips.")
        return []
    log(f"Inbox: {len(new)} new clip(s)")
    jobs = []
    for clip in new:
        try:
            jobs.append(ingest(clip, archive=archive, log=log))
        except Exception as e:   # one bad file shouldn't stop the batch
            log(f"  {clip.name}: FAILED ({e})")
    return jobs

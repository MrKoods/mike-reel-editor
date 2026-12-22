"""Run the pinned HyperFrames CLI (npx) to check and render a composition."""
import shutil
import subprocess

from .config import HYPERFRAMES


def _npx():
    exe = shutil.which("npx")
    if not exe:
        raise FileNotFoundError("npx not found: install Node.js 22 or newer")
    return exe


def check(project_dir):
    r = subprocess.run([_npx(), "--yes", HYPERFRAMES, "check", "--json"], cwd=project_dir, capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr)[-4000:]


def render(project_dir, out_mp4, workers=None):
    cmd = [_npx(), "--yes", HYPERFRAMES, "render", "--output", str(out_mp4)]
    if workers:
        cmd += ["--workers", str(workers)]
    subprocess.run(cmd, cwd=project_dir, check=True)

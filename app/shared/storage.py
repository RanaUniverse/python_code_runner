"""
app/shared/storage.py

Here differne storage thisgns will be deleted
"""

import html
import re
import shutil
from pathlib import Path

from config import settings
from app.shared.models import job_registry

WORKSPACE = settings.workspace_dir
JOB_ID_RE = re.compile(r"[0-9a-f]{8}")  # matches uuid4().hex[:8]


def list_job_dirs() -> list[Path]:
    if not WORKSPACE.is_dir():
        return []
    return sorted(
        p for p in WORKSPACE.iterdir() if p.is_dir() and JOB_ID_RE.fullmatch(p.name)
    )


def dir_size(path: Path) -> int:
    total = 0
    for f in path.rglob("*"):
        try:
            if f.is_symlink() or not f.is_file():
                continue
            total += f.stat().st_size
        except OSError:
            continue  # file vanished or unreadable
    return total


def running_job_ids() -> set[str]:
    return job_registry.ids()


def delete_job_dir(job_id: str) -> str:
    if not JOB_ID_RE.fullmatch(job_id):
        return "❌ Invalid job id."
    if job_id in running_job_ids():
        return "⏳ That job is still running. Use /kill first."

    target = (WORKSPACE / job_id).resolve()

    if target.parent != WORKSPACE:
        return "❌ Path check failed."
    if not target.is_dir():
        return "❌ No such job folder."

    try:
        shutil.rmtree(target)
    except OSError as e:
        return f"❌ Could not delete: {html.escape(str(e))}"
    return f"🗑 Deleted <code>{job_id}</code>."

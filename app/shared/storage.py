"""
app/shared/storage.py

Here differne storage thisgns will be deleted
"""

import re
import shutil
from pathlib import Path

from config import settings
from app.shared.models import jobs

WORKSPACE = settings.workspace_dir
JOB_ID_RE = re.compile(r"[0-9a-f]{8}")  # matches uuid4().hex[:8]


def list_job_dirs() -> list[Path]:
    return sorted(
        p
        for p in WORKSPACE.iterdir()
        if p.is_dir() and JOB_ID_RE.fullmatch(p.name)  # also skips ".home"
    )


def dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def running_job_ids() -> set[str]:
    return {j.job_id for j in jobs.values()}


def delete_job_dir(job_id: str) -> str:
    if not JOB_ID_RE.fullmatch(job_id):
        return "❌ Invalid job id."
    if job_id in running_job_ids():
        return "⏳ That job is still running. Use /kill first."

    root = WORKSPACE.resolve()
    target = (root / job_id).resolve()

    if target.parent != root:
        return f"❌ Path check failed: {target.parent} != {root}"
    if not target.is_dir():
        return "❌ No such job folder."

    shutil.rmtree(target)
    return f"🗑 Deleted <code>{job_id}</code>."
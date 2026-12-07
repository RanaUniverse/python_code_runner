"""
app/shared/runner.py

Here i will keep the different steps of running the terminal code in
the backend
"""

import asyncio
import os
from pathlib import Path
import signal
import shlex

from contextlib import suppress
import sys


from telegram import Message


from app.shared.utils import esc, MB
from app.shared.models import Job
from config import settings

#

WORKSPACE = settings.workspace_dir.resolve()
RUNNER_HOME = WORKSPACE / ".home"


def _clean_path() -> str:
    """PATH without the bot's own venv, so jobs can't pick up the bot's Python."""
    venv_bin = Path(sys.prefix) / "bin"
    parts = [
        p
        for p in os.environ["PATH"].split(os.pathsep)
        if Path(p).resolve() != venv_bin.resolve()
    ]
    return os.pathsep.join(parts)


def build_env() -> dict[str, str]:
    """
    Minimal environment: the job must NOT see BOT_TOKEN or other secrets.
    """
    return {
        # "PATH": os.environ["PATH"],
        "PATH": _clean_path(),
        "HOME": str(RUNNER_HOME),
        "UV_CACHE_DIR": str(RUNNER_HOME / ".cache" / "uv"),
        "LANG": "C.UTF-8",
        "PYTHONUNBUFFERED": "1",  # print() shows up in the log immediately
        "NO_COLOR": "1",
    }


async def kill_group(proc: asyncio.subprocess.Process | None) -> None:
    """
    SIGTERM the whole process group, then SIGKILL if it ignores us.
    """

    if proc is None or proc.returncode is not None:
        return
    with suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGTERM)  # pgid == pid (start_new_session)
    try:
        await asyncio.wait_for(proc.wait(), 5)
    except asyncio.TimeoutError:
        with suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        await proc.wait()


# ---------- running steps ----------
async def run_step(
    job: Job,
    msg: Message,
    name: str,
    argv: list[str],
    cwd: Path,
    log_path: Path,
) -> int:
    job.step = name
    proc = await asyncio.create_subprocess_exec(
        *argv,  # argv list, NO shell
        cwd=cwd,
        env=build_env(),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,  # merge stderr into stdout
        start_new_session=True,  # own process group
    )
    job.proc, job.last_pid = proc, proc.pid
    await msg.reply_html(
        f"▶️ <b>{esc(name)}</b> started\n"
        f"PID: <code>{proc.pid}</code> (PGID: <code>{proc.pid}</code>)\n"
        f"Command: <code>{esc(shlex.join(argv))}</code>"
    )
    max_log = settings.max_log_mb * MB
    try:
        with log_path.open("ab") as fh:
            fh.write(f"$ {shlex.join(argv)}\n".encode())
            assert proc.stdout is not None
            while chunk := await proc.stdout.read(65536):
                if job.log_bytes < max_log:  # keep draining, but stop writing
                    fh.write(chunk)
                    job.log_bytes += len(chunk)
        return await proc.wait()
    finally:
        # also clean up stragglers (children left behind) and handle cancellation
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)

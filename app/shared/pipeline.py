"""
app/bot_tg/pipeline.py

The work done in the pipeline will be here
"""

import asyncio
import logging
import shlex
import shutil
import time
import zipfile
from pathlib import Path

from telegram import Document, Message

from config import settings
from app.shared.models import Job, job_registry
from app.shared.utils import esc, read_tail, tail_html
from app.shared.archive import safe_extract, find_project_root, read_dependencies
from app.shared.runner import run_step

#


log = logging.getLogger(__name__)

WORKSPACE = settings.workspace_dir.resolve()


async def run_pipeline(
    job: Job,
    msg: Message,
    doc: Document,
) -> None:
    """
    I want this will first unzip this and then show the user what command he want to run
    rather it will not run the command by itself first it should ask confirmation from user
    in next step as i thikn?
    """
    workdir = WORKSPACE / job.job_id
    log_path = workdir / "run.log"
    project: Path | None = None
    code: int | None = None
    failed_step: str | None = None
    ran_command: str = "(none ❌❌❌)"
    try:
        workdir.mkdir(parents=True)
        job.step = "downloading"
        await msg.reply_html(
            f"📥 Got <code>{esc(doc.file_name or 'upload.zip')}</code> "
            f"({(doc.file_size or 0) / 1024:.0f} KB)\n"
            f"Job: <code>{job.job_id}</code>"
        )
        zip_path = workdir / "upload.zip"
        await (await doc.get_file()).download_to_drive(custom_path=zip_path)

        job.step = "extracting"
        await asyncio.to_thread(safe_extract, zip_path, workdir / "project")

        project = find_project_root(workdir / "project")

        if (project / "pyproject.toml").is_file():
            deps = read_dependencies(project)
            dep_lines = "\n".join(f"• <code>{esc(d)}</code>" for d in deps[:30])
            if len(deps) > 30:
                dep_lines += f"\n… and {len(deps) - 30} more"
            await msg.reply_html(
                "📦 <code>pyproject.toml</code> found. "
                "Running <code>uv sync</code> to install:\n"
                + (dep_lines or "<i>no dependencies listed</i>")
            )
            steps = [
                ("uv sync", ["uv", "sync"]),
                ("run", shlex.split(settings.run_command)),
            ]
        else:
            await msg.reply_html(
                "ℹ️ No <code>pyproject.toml</code> found, so there is nothing to install. "
                "Running only <code>main.py</code>."
            )
            steps = [
                ("run", ["uv", "run", "--no-project", "main.py"]),
            ]

        try:
            async with asyncio.timeout(settings.run_timeout_seconds):
                for name, argv in steps:
                    ran_command = shlex.join(argv)
                    code = await run_step(job, msg, name, argv, project, log_path)
                    if code != 0 or job.cancelled:
                        failed_step = name
                        break
        except TimeoutError:
            job.timed_out, failed_step = True, job.step

        if job.cancelled:
            status = "⏹ Killed by you"
        elif job.timed_out:
            status = f"⏱ Timed out after {settings.run_timeout_seconds}s"
        elif failed_step:
            status = f"❌ <code>{esc(failed_step)}</code> failed"
        else:
            status = "✅ Finished"

        size = log_path.stat().st_size if log_path.exists() else 0

        await msg.reply_html(
            f"{status}\n\n"
            f"<b>Job:</b> <code>{job.job_id}</code>\n"
            f"<b>Last PID:</b> <code>{job.last_pid}</code>\n"
            f"<b>Exit code:</b> <code>{code}</code>\n"
            f"<b>Duration:</b> {time.monotonic() - job.started:.1f}s\n"
            f"<b>Started:</b> {job.started_indian}\n"
            f"<b>Project dir:</b> <code>{esc(str(project.relative_to(workdir)))}</code>\n"
            f"<b>Command:</b> <code>{esc(ran_command)}</code>\n"
            f"<b>Log size:</b> {size / 1024:.1f} KB"
        )

        tail = tail_html(read_tail(log_path))
        if tail.strip():
            await msg.reply_html(f"<pre>{tail}</pre>")
        if size:
            with log_path.open("rb") as fh:
                await msg.reply_document(
                    fh, filename="output.log", caption="📄 Full log"
                )

    except (ValueError, zipfile.BadZipFile) as e:
        await msg.reply_html(f"❌ {esc(str(e))}")

    except Exception:
        log.exception("job %s crashed", job.job_id)
        await msg.reply_text("💥 Internal error. Check the bot logs.")

    finally:
        job_registry.remove(job.job_id)
        if settings.cleanup_after_run:
            await asyncio.to_thread(shutil.rmtree, workdir, True)

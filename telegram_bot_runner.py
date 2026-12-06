"""Telegram zip runner: zip -> extract -> `uv sync` -> `uv run main.py` -> report."""

from __future__ import annotations

import asyncio
import html
import logging
import os
import re
import shlex
import shutil
import signal
import stat
import time
import uuid
import zipfile

from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from telegram import Document, Message, Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from config import settings

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
# httpx logs full request URLs at INFO, and Telegram URLs contain your bot token!
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("zip-runner")

MB = 1024 * 1024
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
WORKSPACE = settings.workspace_dir.resolve()
RUNNER_HOME = WORKSPACE / ".home"  # shared HOME so uv cache / pythons are reused
esc = html.escape


@dataclass
class Job:
    job_id: str
    user_id: int
    started: float = field(
        default_factory=time.monotonic,
    )
    started_utc: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S UTC"
        ),
    )
    step: str = "starting"
    proc: asyncio.subprocess.Process | None = None
    last_pid: int | None = None
    cancelled: bool = False
    timed_out: bool = False
    log_bytes: int = 0


jobs: dict[int, Job] = {}  # user_id -> running job (one job per user)


# ---------- helpers ----------
def build_env() -> dict[str, str]:
    """
    Minimal environment: the job must NOT see BOT_TOKEN or other secrets.
    """
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(RUNNER_HOME),
        "UV_CACHE_DIR": str(RUNNER_HOME / ".cache" / "uv"),
        "LANG": "C.UTF-8",
        "PYTHONUNBUFFERED": "1",  # print() shows up in the log immediately
        "NO_COLOR": "1",
    }


def safe_extract(
    zip_path: Path,
    dest: Path,
) -> None:
    """
    Extract with zip-slip, symlink, and size checks.
    """

    dest.mkdir(parents=True, exist_ok=True)
    dest = dest.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        infos = zf.infolist()
        if len(infos) > settings.max_files_in_zip:
            raise ValueError("Zip has too many files.")

        if sum(i.file_size for i in infos) > settings.max_unzipped_mb * MB:
            raise ValueError("Zip is too big when unzipped.")

        for info in infos:
            if stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError(f"Symlinks are not allowed: {info.filename}")

            target = (dest / info.filename).resolve()
            if not target.is_relative_to(dest):  # zip-slip check
                raise ValueError(f"Unsafe path in zip: {info.filename}")
        zf.extractall(dest)


def find_project_root(src: Path) -> Path:
    if (src / "main.py").is_file():
        return src
    entries = [p for p in src.iterdir() if p.name != "__MACOSX"]
    if len(entries) == 1 and entries[0].is_dir() and (entries[0] / "main.py").is_file():
        return entries[0]  # zip made as "myproject/..." (one top folder)
    raise ValueError("main.py not found at the zip root (or in a single top folder).")


def read_tail(path: Path, n_bytes: int = 16_000) -> str:
    if not path.exists():
        return ""
    with path.open("rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - n_bytes))
        return f.read().decode(errors="replace")


def tail_html(text: str, limit: int = 3800) -> str:
    """Last N chars, ANSI removed, HTML-escaped, guaranteed under Telegram's 4096 limit."""
    text = ANSI_RE.sub("", text)[-settings.tail_chars :]
    out = esc(text)
    while len(out) > limit:  # escaping can grow the text (< -> &lt;)
        text = text[len(text) // 2 :]
        out = esc(text)
    return out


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


async def run_pipeline(job: Job, msg: Message, doc: Document) -> None:
    workdir = WORKSPACE / job.job_id
    log_path = workdir / "run.log"
    project: Path | None = None
    code: int | None = None
    failed_step: str | None = None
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

        steps = [
            ("uv sync", ["uv", "sync"]),
            ("run", shlex.split(settings.run_command)),
        ]
        try:
            async with asyncio.timeout(settings.run_timeout_seconds):
                for name, argv in steps:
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
            f"<b>Started:</b> {job.started_utc}\n"
            f"<b>Project dir:</b> <code>{esc(str(project.relative_to(workdir)))}</code>\n"
            f"<b>Command:</b> <code>{esc(settings.run_command)}</code>\n"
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
        jobs.pop(job.user_id, None)
        if settings.cleanup_after_run:
            await asyncio.to_thread(shutil.rmtree, workdir, True)


# ---------- handlers ----------
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_html(
        "👋 Send me a <b>.zip</b> with <code>main.py</code> inside.\n"
        "I will run <code>uv sync</code> then "
        f"<code>{esc(settings.run_command)}</code> and send the output.\n\n"
        "/status - current job\n/kill - stop current job"
    )


async def on_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user = update.effective_message, update.effective_user
    if msg is None or user is None:
        return None

    doc = msg.document
    if user.id in jobs:
        await msg.reply_text("⏳ A job is already running. Use /status or /kill.")
        return
    if not (doc.file_name or "").lower().endswith(".zip"):
        await msg.reply_text("Please send a .zip file.")
        return
    if (doc.file_size or 0) > settings.max_zip_mb * MB:
        await msg.reply_text(f"Zip is too big (max {settings.max_zip_mb} MB).")
        return

    job = Job(job_id=uuid.uuid4().hex[:8], user_id=user.id)
    jobs[user.id] = job  # reserve the slot BEFORE any await (no race)
    # don't await the job here, or the bot freezes and /kill can't arrive
    context.application.create_task(run_pipeline(job, msg, doc), update=update)


async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    job = jobs.get(update.effective_user.id)
    if not job:
        await update.effective_message.reply_text("😴 No job running.")
        return
    await update.effective_message.reply_html(
        f"🔄 Job <code>{job.job_id}</code>\n"
        f"Step: <b>{esc(job.step)}</b>\n"
        f"PID: <code>{job.last_pid}</code>\n"
        f"Running for: {time.monotonic() - job.started:.0f}s\n"
        f"Log: {job.log_bytes / 1024:.1f} KB"
    )


async def kill_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    job = jobs.get(update.effective_user.id)
    if not job:
        await update.effective_message.reply_text("😴 No job running.")
        return
    job.cancelled = True
    await kill_group(job.proc)
    await update.effective_message.reply_text("🛑 Kill signal sent.")


def check_uv_details():
    """
    I will run this to check the solution of the uv
    to first check if uv is installed and the place to keep the uv packages
    """

    if shutil.which("uv") is None:
        raise SystemExit("`uv` was not found in PATH.")

    (RUNNER_HOME / ".cache" / "uv").mkdir(parents=True, exist_ok=True)


def main() -> None:

    check_uv_details()

    app = (
        Application.builder()
        .token(settings.bot_token.get_secret_value())
        .read_timeout(60)
        .write_timeout(60)
        .build()
    )

    allowed_users = filters.User(
        user_id=settings.allowed_user_ids
    )  # others: silently ignored

    app.add_handler(
        CommandHandler(
            ["start", "help"],
            start_cmd,
        )
    )

    app.add_handler(CommandHandler("status", status_cmd, filters=allowed_users))
    app.add_handler(CommandHandler("kill", kill_cmd, filters=allowed_users))
    app.add_handler(MessageHandler(allowed_users & filters.Document.ALL, on_document))

    log.info("Bot started.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()

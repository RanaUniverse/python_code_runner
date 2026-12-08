"""
app/bot_tg/handlers_jobs.py

Here it will have the ideas of how to handle jobs related commands form admin
"""

import functools
import html

from telegram import Update
from telegram.ext import ContextTypes

from config import settings
from app.shared.models import Job, job_registry

#


def admin_only(func):
    """Run the handler only for admins; everyone else gets a short refusal."""

    @functools.wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        message = update.effective_message
        if not user or not message:
            return
        if user.id not in settings.bot_admin_user_ids:
            await message.reply_text("⛔ Not allowed.")
            return
        return await func(update, context)

    return wrapper


def _format_job(job: Job, show_user: bool = True) -> str:
    flags = []
    if job.cancelled:
        flags.append("⏹ cancelled")
    if job.timed_out:
        flags.append("⏱ timed out")

    lines = [f"🔹 <code>{job.job_id}</code>"]
    if show_user:
        lines[0] += f" · user <code>{job.user_id}</code>"
    lines.append(f"    ⚙️ {html.escape(job.step)} · ⏱ {job.elapsed:.0f}s")
    lines.append(f"    🕒 {html.escape(job.started_indian)}")
    if job.last_pid:
        lines.append(f"    🧩 PID <code>{job.last_pid}</code>")
    if flags:
        lines.append("    " + ", ".join(flags))
    return "\n".join(lines)


async def _reply_in_chunks(message, header: str, blocks: list[str]) -> None:
    """Telegram caps messages at 4096 chars, so split long lists."""
    chunk = header
    for block in blocks:
        if len(chunk) + len(block) + 2 > 3800:
            await message.reply_text(chunk)
            chunk = ""
        chunk += ("\n\n" if chunk else "") + block
    if chunk:
        await message.reply_text(chunk)


@admin_only
async def all_global_jobs_cmd(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    message = update.effective_message
    jobs = job_registry.all()
    if not jobs:
        await message.reply_text("📭 No jobs running right now.")
        return

    jobs.sort(key=lambda j: j.started)  # oldest first
    users = len({j.user_id for j in jobs})
    header = f"📋 <b>{len(jobs)} running job(s)</b> from {users} user(s)"
    await _reply_in_chunks(message, header, [_format_job(j) for j in jobs])


@admin_only
async def jobs_of_user_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message

    if not context.args:
        await message.reply_text("Usage: /jobs_of_user &lt;user_id&gt;")
        return
    try:
        target_id = int(context.args[0])
    except ValueError:
        await message.reply_text("user_id must be a number.")
        return

    jobs = job_registry.of_user(target_id)
    if not jobs:
        await message.reply_text(
            f"📭 User <code>{target_id}</code> has no running jobs."
        )
        return

    jobs.sort(key=lambda j: j.started)
    header = (
        f"📋 User <code>{target_id}</code>: "
        f"<b>{len(jobs)}/{settings.max_jobs_per_user}</b> job(s)"
    )
    await _reply_in_chunks(
        message, header, [_format_job(j, show_user=False) for j in jobs]
    )

"""
app/bot_tg/command_handlers.py

Here i will write the commands handlers in one place
"""

import time


from telegram import Update
from telegram.ext import ContextTypes


from app.shared.logger_related import RanaLogger
from app.shared.utils import esc, human_size
from config import settings
from app.shared.models import job_registry

from app.shared.runner import kill_group

#


SHOW_SIZE_USAGE = (
    "<b>Usage</b>: <code>/show_size &lt;bytes&gt;</code>\n"
    "Example: <code>/show_size 5242880</code>  -> 5.00 MB"
)


async def show_size_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if not message:
        return

    if not context.args:
        await message.reply_text(SHOW_SIZE_USAGE)
        return

    try:
        num = int(context.args[0])
    except ValueError:
        await message.reply_text(
            f"'{context.args[0]}' is not a number.\n\n{SHOW_SIZE_USAGE}"
        )
        return

    if num <= 0:
        await message.reply_text(SHOW_SIZE_USAGE)
        return

    await message.reply_text(f"{num} bytes = {human_size(num)}")


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if not message or not chat or not user:
        RanaLogger.warning(
            "msg,chat,user must present in call song link from message",
        )
        return

    await message.reply_html(
        "👋 Send me a <b>.zip</b> with <code>main.py</code> inside.\n"
        "I will run <code>uv sync</code> then "
        f"<code>{esc(settings.run_command)}</code> and send the output.\n\n"
        "/status - current job\n/kill - stop current job\n"
        "For now the upper 2 commadn will run for all allowed users only"
    )


async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or not user:
        RanaLogger.warning(
            "msg,chat,user must present in call song link from message",
        )
        return

    user_jobs = job_registry.of_user(user.id)
    if not user_jobs:
        await message.reply_text("😴 No job running.")
        return

    blocks = [
        f"🔄 Job <code>{job.job_id}</code>\n"
        f"Step: <b>{esc(job.step)}</b>\n"
        f"PID: <code>{job.last_pid}</code>\n"
        f"Running for: {time.monotonic() - job.started:.0f}s\n"
        f"Log: {job.log_bytes / 1024:.1f} KB"
        for job in user_jobs
    ]
    await message.reply_html("\n\n".join(blocks))


async def kill_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message, user = update.effective_message, update.effective_user
    if not message or not user:
        return

    user_jobs = job_registry.of_user(user.id)
    if not user_jobs:
        await message.reply_text("😴 No job running.")
        return

    arg = context.args[0] if context.args else None

    if arg == "all":
        targets = user_jobs
    elif arg is None and len(user_jobs) == 1:
        targets = user_jobs  # only one job, no need to ask
    elif arg is None:
        ids = ", ".join(j.job_id for j in user_jobs)
        await message.reply_html(
            "Which one? /kill &lt;job_id&gt; or /kill all\n" f"Running: {ids}"
        )
        return
    else:
        targets = [j for j in user_jobs if j.job_id == arg]
        if not targets:
            await message.reply_text("❌ You have no running job with that id.")
            return

    for job in targets:
        job.cancelled = True
        await kill_group(job.proc)
    await message.reply_text(f"🛑 Kill signal sent to {len(targets)} job(s).")

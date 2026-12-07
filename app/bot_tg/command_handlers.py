"""
app/bot_tg/command_handlers.py

Here i will write the commands handlers in one place
"""

import time


from telegram import Update
from telegram.ext import ContextTypes


from app.shared.logger_related import RanaLogger
from app.shared.utils import esc
from config import settings
from app.shared.models import jobs

from app.shared.runner import kill_group

#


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
        "/status - current job\n/kill - stop current job"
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

    job = jobs.get(user.id)
    if not job:
        await message.reply_text("😴 No job running.")
        return

    await message.reply_html(
        f"🔄 Job <code>{job.job_id}</code>\n"
        f"Step: <b>{esc(job.step)}</b>\n"
        f"PID: <code>{job.last_pid}</code>\n"
        f"Running for: {time.monotonic() - job.started:.0f}s\n"
        f"Log: {job.log_bytes / 1024:.1f} KB"
    )


async def kill_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or not user:
        RanaLogger.warning(
            "msg,chat,user must present in call song link from message",
        )
        return

    job = jobs.get(user.id)
    if not job:
        await message.reply_text("😴 No job running.")
        return
    job.cancelled = True
    await kill_group(job.proc)
    await message.reply_text("🛑 Kill signal sent.")

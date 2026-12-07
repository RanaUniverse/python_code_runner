"""
app/bot_tg/handlers.py

Here i will keep the handlers
"""

import uuid

from telegram import Update
from telegram.ext import ContextTypes


from config import settings
from app.shared.models import jobs, Job
from app.shared.utils import MB
from app.shared.logger_related import RanaLogger
from app.shared.pipeline import run_pipeline


async def on_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or not user:
        RanaLogger.warning(
            "msg,chat,user must present in call song link from message",
        )
        return

    doc = message.document
    if not doc:
        RanaLogger.warning(
            "This fun run when document is present so it should not happens"
        )
        return None

    if user.id in jobs:
        await message.reply_text("⏳ A job is already running. Use /status or /kill.")
        return
    if not (doc.file_name or "").lower().endswith(".zip"):
        await message.reply_text("Please send a .zip file.")
        return
    if (doc.file_size or 0) > settings.max_zip_mb * MB:
        await message.reply_text(f"Zip is too big (max {settings.max_zip_mb} MB).")
        return

    job = Job(job_id=uuid.uuid4().hex[:8], user_id=user.id)
    jobs[user.id] = job  # reserve the slot BEFORE any await (no race)
    # don't await the job here, or the bot freezes and /kill can't arrive
    context.application.create_task(run_pipeline(job, message, doc), update=update)

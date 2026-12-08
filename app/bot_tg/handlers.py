"""
app/bot_tg/handlers.py

Here i will keep the handlers
"""

import asyncio
import html
from pathlib import Path
import uuid

from telegram import Update
from telegram.ext import ContextTypes


from config import settings
from app.shared.models import jobs, Job, jobs_of
from app.shared.utils import MB, human_size
from app.shared.logger_related import RanaLogger
from app.shared.pipeline import run_pipeline
from app.shared import storage

#

FILE_EMOJI = {
    ".zip": "🗜️",
    ".pdf": "📕",
    ".txt": "📝",
    ".md": "📝",
    ".py": "🐍",
    ".json": "🧾",
    ".csv": "📊",
    ".xlsx": "📊",
    ".png": "🖼️",
    ".jpg": "🖼️",
    ".jpeg": "🖼️",
    ".mp3": "🎵",
    ".mp4": "🎬",
}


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

    name = doc.file_name or "unnamed"
    ext = Path(name).suffix.lower()
    emoji = FILE_EMOJI.get(ext, "📄")

    lines = [
        f"{emoji} <b>{html.escape(name)}</b>",
        "",
        f"📦 <b>Size:</b> {human_size(doc.file_size)}",
        f"🏷️ <b>Type:</b> <code>{html.escape(doc.mime_type or 'unknown')}</code>",
        f"🆔 <b>ID:</b> <code>{doc.file_unique_id}</code>",
    ]

    if ext == ".zip":
        # i thnk this block will not executes as this will done by
        # another handler there, so i think so
        RanaLogger.warning("Why zip comes in documetns")
        limit = settings.max_zip_mb
        too_big = (doc.file_size or 0) > limit * MB
        if too_big:
            lines += ["", f"🚫 Too big for the pipeline (max {limit} MB)."]
        else:
            lines += ["", "✅ Looks like a valid zip, I can process this one!"]
    else:
        lines += ["", "💡 Send a <code>.zip</code> if you want me to run the pipeline."]

    await message.reply_text(
        "\n".join(lines),
        do_quote=True,
    )


async def on_zip_file(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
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
        await message.reply_text(
            "⏳ Already A job is already running. Use /status or /kill."
            "I will also run this at side",
        )

    if not (doc.file_name or "").lower().endswith(".zip"):
        await message.reply_text("Please send a .zip file.")
        return

    if (doc.file_size or 0) > settings.max_zip_mb * MB:
        await message.reply_text(f"Zip is too big (max {settings.max_zip_mb} MB).")
        return

    # TODO i will make this form config later
    if len(jobs_of(user.id)) >= 10:
        await message.reply_text(
            f"⏳ You already have {10} jobs running. " "Use /status or /kill."
        )
        return

    job = Job(
        job_id=uuid.uuid4().hex[:8],
        user_id=user.id,
    )
    jobs[job.job_id] = job  # reserve the slot BEFORE any await (no race)
    # don't await the job here, or the bot freezes and /kill can't arrive
    context.application.create_task(run_pipeline(job, message, doc), update=update)


async def list_dirs_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or not user:
        RanaLogger.warning(
            "msg,chat,user must present in call song link from message",
        )
        return

    dirs = await asyncio.to_thread(storage.list_job_dirs)
    if not dirs:
        await message.reply_text("📭 Workspace is empty.")
        return

    running = storage.running_job_ids()
    lines = []
    for d in dirs:
        size = await asyncio.to_thread(storage.dir_size, d)
        tag = " 🔄 running" if d.name in running else ""
        lines.append(f"<code>{d.name}</code>  {size / 1024:.0f} KB{tag}")
    await message.reply_html("\n".join(lines))


async def delete_dir_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or not user:
        RanaLogger.warning(
            "msg,chat,user must present in call song link from message",
        )
        return

    if not context.args:
        await message.reply_text("Usage: /delete_dir <job_id>")
        return
    msg = await asyncio.to_thread(storage.delete_job_dir, context.args[0])
    await message.reply_html(msg)

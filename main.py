"""
Telegram zip runner: zip -> extract -> `uv sync` -> `uv run main.py` -> report.
"""

import html
import logging
import re
import shutil


from telegram import Update
from telegram.ext import (
    CommandHandler,
    MessageHandler,
    filters,
)

from config import settings


from app.bot_tg.application import application as app
from app.bot_tg.command_handlers import start_cmd, status_cmd, kill_cmd, show_size_cmd
from app.bot_tg.handlers import list_dirs_cmd, delete_dir_cmd
from app.bot_tg.handlers import on_document, on_zip_file
from app.bot_tg.handlers_jobs import all_global_jobs_cmd, jobs_of_user_cmd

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

    allowed_users = filters.User(user_id=settings.bot_allowed_user_ids)

    app.add_handler(
        CommandHandler(
            ["start", "help"],
            start_cmd,
        )
    )

    app.add_handler(MessageHandler(allowed_users & filters.Document.ZIP, on_zip_file))
    app.add_handler(MessageHandler(allowed_users & filters.Document.ALL, on_document))
    app.add_handler(CommandHandler("status", status_cmd, filters=allowed_users))
    app.add_handler(CommandHandler("kill", kill_cmd, filters=allowed_users))
    app.add_handler(CommandHandler("list_dirs", list_dirs_cmd, filters=allowed_users))
    app.add_handler(CommandHandler("delete_dir", delete_dir_cmd, filters=allowed_users))
    app.add_handler(CommandHandler("show_size", show_size_cmd))

    app.add_handler(CommandHandler("all_global_jobs", all_global_jobs_cmd))
    app.add_handler(CommandHandler("jobs_of_user", jobs_of_user_cmd))

    log.info("Bot started.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()

"""
app/bot_tg/command_registry.py

One list of every command. It is used to register the handlers
AND to build the /admin_commands help, so they can't get out of sync.
"""

import html
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any


from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, filters


from config import settings
from app.bot_tg.access import admin_only
from app.bot_tg.command_handlers import start_cmd, status_cmd, kill_cmd, show_size_cmd
from app.bot_tg.handlers import list_dirs_cmd, delete_dir_cmd
from app.bot_tg.handlers_jobs import all_global_jobs_cmd, jobs_of_user_cmd

#


esc = html.escape

Handler = Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]

type App = Application[
    Any,
    Any,
    Any,
    Any,
    Any,
    Any,
]


class Access(Enum):
    PUBLIC = "🌍 Everyone"
    USER = "👤 Allowed users"
    ADMIN = "🛡 Admins only"


@dataclass(frozen=True)
class Cmd:
    names: tuple[str, ...]  # first name is the one shown in help
    handler: Handler
    access: Access
    description: str
    usage: str = ""  # arguments only, e.g. "<user_id>"


async def admin_commands_cmd(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    if not message:
        return

    blocks = [
        "🛠 <b>Bot commands</b>\n"
        "Zip flow: send a <code>.zip</code> → extract → <code>uv sync</code> "
        "→ <code>uv run main.py</code> → report."
    ]

    for access in (Access.ADMIN, Access.USER, Access.PUBLIC):
        cmds = [c for c in COMMANDS if c.access is access]
        if not cmds:
            continue
        lines = [f"<b>{access.value}</b>"]
        for c in cmds:
            usage = f" {esc(c.usage)}" if c.usage else ""
            lines.append(f"/{c.names[0]}{usage}\n    {esc(c.description)}")
        blocks.append("\n".join(lines))

    await message.reply_html("\n\n".join(blocks))


COMMANDS: list[Cmd] = [
    # --- public ---
    Cmd(
        ("start", "help"),
        start_cmd,
        Access.PUBLIC,
        "Show the welcome message",
    ),

    # --- allowed users ---
    Cmd(
        ("status",),
        status_cmd,
        Access.USER,
        "Show your running jobs",
    ),
    Cmd(
        ("kill",),
        kill_cmd,
        Access.USER,
        "Stop one of your jobs",
        "<job_id>",
    ),
    Cmd(
        ("show_size",),
        show_size_cmd,
        Access.USER,
        "Show size info",
    ),
    
    # --- admins ---
    Cmd(
        ("admin_commands",),
        admin_commands_cmd,
        Access.ADMIN,
        "Show this page",
    ),
    Cmd(
        ("all_global_jobs",),
        all_global_jobs_cmd,
        Access.ADMIN,
        "List running jobs of all users",
    ),
    Cmd(
        ("jobs_of_user",),
        jobs_of_user_cmd,
        Access.ADMIN,
        "List running jobs of one user",
        "<user_id>",
    ),
    Cmd(
        ("list_dirs",),
        list_dirs_cmd,
        Access.ADMIN,
        "List job folders in the workspace",
    ),
    Cmd(
        ("delete_dir",),
        delete_dir_cmd,
        Access.ADMIN,
        "Delete a finished job's folder",
        "<job_id>",
    ),
]


def register_commands(app: App) -> None:
    allowed_users = filters.User(user_id=settings.bot_allowed_user_ids)

    for c in COMMANDS:
        handler = c.handler
        flt = None
        if c.access is Access.USER:
            flt = allowed_users  # others get no reply, as before
        elif c.access is Access.ADMIN:
            handler = admin_only(handler)  # others get "⛔ Not allowed."
        app.add_handler(CommandHandler(list(c.names), handler, filters=flt))

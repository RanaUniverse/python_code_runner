"""
app/bot_tg/access.py

Access-control helpers
"""

import functools
from collections.abc import Awaitable, Callable


from telegram import Update
from telegram.ext import ContextTypes


from config import settings

#


type Handler = Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]


def admin_only(func: Handler) -> Handler:
    """Run the handler only for admins; everyone else gets a short refusal."""

    @functools.wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        message = update.effective_message
        if not user or not message:
            return
        if user.id not in settings.bot_admin_user_ids:
            await message.reply_text("⛔ Not allowed - Admin Only.")
            return
        await func(update, context)

    return wrapper

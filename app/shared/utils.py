"""
app/shared/utils.py

Here i will do keep the utils things
"""

import html
from pathlib import Path
import os
import re

from config import settings

#


MB = 1024 * 1024
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def esc(text: object) -> str:
    return html.escape(str(text))


def human_size(num: int | None) -> str:
    """
    Take the bytes number and return the size readable
    """
    if not num:
        return "unknown"
    size = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.2f} {unit}"
        size /= 1024

    # Unreachable but for type checker only Below.
    # The return is now dedented to sit after the loop, so it only
    # runs if the loop finishes without returning, which can't happen
    # because the GB pass always returns. The type checker sees a str
    # on every path, so the error goes away.
    return f"This will never Return {size}"


def read_tail(path: Path, n_bytes: int = 16_000) -> str:
    if not path.exists():
        return ""
    with path.open("rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - n_bytes))
        return f.read().decode(errors="replace")


def tail_html(text: str, limit: int = 3800) -> str:
    """
    Last N chars, ANSI removed, HTML-escaped, guaranteed under Telegram's 4096 limit.
    """

    text = ANSI_RE.sub("", text)[-settings.tail_chars :]
    out = esc(text)
    while len(out) > limit:  # escaping can grow the text (< -> &lt;)
        text = text[len(text) // 2 :]
        out = esc(text)
    return out

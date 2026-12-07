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
esc = html.escape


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

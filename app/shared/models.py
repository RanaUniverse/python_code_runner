"""
app/bot_tg/models.py

Here i will keep the models to easy use
"""

import asyncio
import time

from dataclasses import dataclass
from dataclasses import field

from datetime import datetime, timezone, timedelta

#

IST = timezone(timedelta(hours=5, minutes=30), name="Indian Time IST")


@dataclass
class Job:
    job_id: str
    user_id: int
    started: float = field(default_factory=time.monotonic)
    started_indian: str = field(
        default_factory=lambda: datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S %Z")
    )
    step: str = "starting"
    proc: asyncio.subprocess.Process | None = None
    last_pid: int | None = None
    cancelled: bool = False
    timed_out: bool = False
    log_bytes: int = 0


jobs: dict[str, Job] = {}


def jobs_of(user_id: int) -> list[Job]:
    """
    This will return all the Job for a user
    """
    return [j for j in jobs.values() if j.user_id == user_id]

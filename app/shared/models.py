"""
app/bot_tg/models.py

Here i will keep the models to easy use
"""

import asyncio
import uuid
import time

from dataclasses import dataclass
from dataclasses import field

from datetime import datetime, timezone, timedelta

#

IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def _new_job_id() -> str:
    return uuid.uuid4().hex[:8]


@dataclass
class Job:
    user_id: int
    job_id: str = field(default_factory=_new_job_id)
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
    finished: float | None = None  # keep the value of seconds monotonic when finished

    @property
    def elapsed(self) -> float:
        """
        This help to know how much time it takes to do this till the moment i call this?
        frozen once finished.
        """
        end = self.finished if self.finished is not None else time.monotonic()

        return end - self.started


class JobRegistry:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}

    def add(self, job: Job) -> None:
        self._jobs[job.job_id] = job

    def remove(self, job_id: str) -> None:
        self._jobs.pop(job_id, None)

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def of_user(self, user_id: int) -> list[Job]:
        return [j for j in self._jobs.values() if j.user_id == user_id]

    def count_of_user(self, user_id: int) -> int:
        return sum(1 for j in self._jobs.values() if j.user_id == user_id)

    def get_for_user(self, job_id: str, user_id: int) -> Job | None:
        """
        Returns the job if the job owner is the same
        """
        job = self._jobs.get(job_id)
        if job and job.user_id == user_id:
            return job

        return None

    def all(self) -> list[Job]:
        """
        This is mainly used by the admins to know about the job status
        """
        return list(self._jobs.values())

    def ids(self) -> set[str]:
        return set(self._jobs)

    
job_registry = JobRegistry()

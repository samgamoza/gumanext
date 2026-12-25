"""Background jobs on a host that runs no worker: whoever changes something also runs what became due.

Used by staging on Vercel (RUN_JOBS_IN_REQUESTS, docs/STAGING_VERCEL.md). Timed work (reminders, weekly summaries,
domain re-checks) needs the real worker and does not happen there.
"""

from __future__ import annotations

import logging
import time

from app.core.config import Settings
from app.db import session
from app.services.job_queue import JobQueue
from app.workers.factory_worker import FactoryWorker

logger = logging.getLogger("gumanext.worker")


def run_due_jobs(settings: Settings) -> int:
    """Never raises: the request itself has already succeeded. What is left over runs with the next request."""
    stop_at = time.monotonic() + settings.request_jobs_seconds
    done = 0
    try:
        with session.SessionLocal() as db:
            JobQueue(db).recover_stale()
        worker = FactoryWorker(session.SessionLocal, settings)
        while time.monotonic() < stop_at and worker.process_one():
            done += 1
    except Exception:  # noqa: BLE001
        logger.exception("running due jobs failed")
    return done

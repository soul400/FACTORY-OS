"""Persistent background worker polling PostgreSQL task queue."""

import logging
import signal
import socket
import time

from core.agents.runtime import execute_task
from core.config import get_settings
from core.orchestration.queue import claim_next_queued_task
from infrastructure.database.session import SessionLocal

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("factory_os.worker")

_STOP = False


def _handle_signal(signum, frame):
    global _STOP
    logger.info("Received signal %s, shutting down worker cleanly...", signum)
    _STOP = True


def run_once(worker_id: str) -> bool:
    """Claim and execute a single queued task if available. Returns True if work was processed."""
    db = SessionLocal()
    try:
        task = claim_next_queued_task(db, worker_id=worker_id)
        if task is None:
            return False
        logger.info("Claimed task %s (%s)", task.id, task.title)
        execution = execute_task(db, task)
        logger.info("Finished task %s with status=%s (execution=%s)", task.id, task.status, execution.id)
        return True
    finally:
        db.close()


def main() -> None:
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    settings = get_settings()
    worker_id = f"worker-{socket.gethostname()}"
    logger.info("Starting FACTORY OS Worker (%s), poll_interval=%.2fs", worker_id, settings.worker_poll_interval_seconds)

    while not _STOP:
        try:
            processed = run_once(worker_id)
            if not processed:
                time.sleep(settings.worker_poll_interval_seconds)
        except Exception as exc:
            logger.exception("Worker loop error: %s", exc)
            time.sleep(settings.worker_poll_interval_seconds)


if __name__ == "__main__":
    main()

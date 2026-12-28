"""Persistent background worker polling PostgreSQL task queue."""

import logging
import signal
import socket
import time
from threading import Thread, Event
from uuid import uuid4
from core.orchestration.lifecycle import HEARTBEAT_SECONDS, heartbeat, recover_expired_leases, LostLease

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
        heartbeat(db, worker_id)
        recover_expired_leases(db)
        from core.mobility.service import process_expired_secondments
        if process_expired_secondments(db, actor_id=f"worker:{worker_id}"):
            db.commit()
        task = claim_next_queued_task(db, worker_id=worker_id)
        if task is None:
            return False
        logger.info("Claimed task %s", task.id)
        stop_renewal = Event()
        task_id, token, generation = task.id, task.lease_token, task.lease_generation
        def renew():
            while not stop_renewal.wait(HEARTBEAT_SECONDS):
                try:
                    with SessionLocal() as renew_db:
                        heartbeat(renew_db, worker_id, task_id, token, generation)
                except LostLease:
                    return
                except Exception:
                    logger.exception("Heartbeat failed")
        thread = Thread(target=renew, daemon=True)
        thread.start()
        try:
            execution = execute_task(db, task)
            logger.info("Finished task %s with status=%s (execution=%s)", task.id, task.status, execution.id)
        except LostLease:
            logger.warning("Worker lost ownership of %s", task_id)
        finally:
            stop_renewal.set()
            thread.join(timeout=15)
        return True
    finally:
        db.close()


def main() -> None:
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    settings = get_settings()
    worker_id = f"worker-{socket.gethostname()}-{uuid4().hex[:12]}"
    logger.info("Starting FACTORY OS Worker (%s), poll_interval=%.2fs", worker_id, settings.worker_poll_interval_seconds)

    while not _STOP:
        try:
            processed = run_once(worker_id)
            if not processed:
                from core.workforce.builder import tick
                with SessionLocal() as queue_db:
                    processed = tick(queue_db)
            if not processed:
                time.sleep(settings.worker_poll_interval_seconds)
        except Exception as exc:
            logger.exception("Worker loop error: %s", exc)
            time.sleep(settings.worker_poll_interval_seconds)


if __name__ == "__main__":
    main()

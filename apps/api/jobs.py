"""Database-backed background jobs (no external queue needed).

Each API process runs one worker thread. Jobs are claimed with a conditional UPDATE, so several processes can run
workers safely. A job whose heartbeat is older than STALE_AFTER (e.g. the process crashed) is re-queued.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
from typing import Optional

from sqlalchemy import select, update

from apps.api import models
from apps.api.database import SessionLocal
from apps.api.models import JobStatus, utcnow
from apps.api.services import audit, build_request, get_ai, persist_result
from packages.llm.base import ProviderError

log = logging.getLogger("indopsyche.jobs")
STALE_AFTER = dt.timedelta(minutes=15)


def requeue_stale() -> int:
    with SessionLocal() as db:
        cutoff = utcnow() - STALE_AFTER
        res = db.execute(update(models.Job).where(models.Job.status == JobStatus.RUNNING,
                                                  models.Job.heartbeat_at < cutoff)
                         .values(status=JobStatus.QUEUED))
        db.commit()
        if res.rowcount:
            log.warning("Re-queued %d stale job(s)", res.rowcount)
        return res.rowcount


def claim_next() -> Optional[int]:
    with SessionLocal() as db:
        for job_id in db.scalars(select(models.Job.id).where(models.Job.status == JobStatus.QUEUED)
                                 .order_by(models.Job.id).limit(5)).all():
            now = utcnow()
            res = db.execute(update(models.Job).where(models.Job.id == job_id, models.Job.status == JobStatus.QUEUED)
                             .values(status=JobStatus.RUNNING, started_at=now, heartbeat_at=now))
            db.commit()
            if res.rowcount == 1:
                return job_id
    return None


def process_job(job_id: int) -> None:
    ai = get_ai()
    with SessionLocal() as db:
        job = db.get(models.Job, job_id)
        if job is None:
            return
        inst = db.get(models.Instrument, job.instrument_id) if job.instrument_id else None
        user = db.get(models.User, job.created_by) if job.created_by else None
        if inst is None or user is None:
            job.status, job.finished_at = JobStatus.FAILED, utcnow()
            job.errors = [{"error": "Instrument or user no longer exists"}]
            db.commit()
            return
        ai.sync_knowledge(db)
        project = inst.project
        force = bool(job.params.get("force"))
        n = job.params.get("num_candidates") or ai.settings.num_candidates
        items = list(inst.items)
        job.total = len(items)
        db.commit()
        for item in items:
            db.refresh(job)
            if job.status == JobStatus.CANCELLED:
                log.info("Job %d cancelled", job_id)
                break
            if item.candidates and not force:
                job.skipped += 1
            else:
                try:
                    from apps.api.services import collect_feedback
                    req = build_request(item, project, num_candidates=n, feedback=collect_feedback(item))
                    result = ai.orchestrator.run(req)
                    run, created = persist_result(db, item, result, user, ai.weights.as_dict())
                    audit(db, user, "adapt", "item", item.id, project.id, run_id=run.id, job_id=job.id,
                          provider=run.model_version, candidates=[c.id for c in created])
                    job.done += 1
                except ProviderError as e:
                    db.rollback()
                    db.refresh(job)
                    job.failed += 1
                    job.errors = [*job.errors, {"item_id": item.id, "item_number": item.item_number,
                                                "error": str(e)[:500]}]
                except Exception as e:  # noqa: BLE001 - one bad item must not kill the whole job
                    log.exception("Job %d item %d failed", job_id, item.id)
                    db.rollback()
                    db.refresh(job)
                    job.failed += 1
                    job.errors = [*job.errors, {"item_id": item.id, "item_number": item.item_number,
                                                "error": f"Internal error: {type(e).__name__}"}]
            job.heartbeat_at = utcnow()
            db.commit()
        db.refresh(job)
        if job.status != JobStatus.CANCELLED:
            job.status = JobStatus.FAILED if job.failed and not job.done and not job.skipped else JobStatus.COMPLETED
            if project.status in ("DRAFT", "ADAPTING") and job.done:
                project.status = "REVIEWING"
        job.finished_at = utcnow()
        audit(db, user, "job_finished", "job", job.id, project.id, status=job.status, done=job.done,
              failed=job.failed, skipped=job.skipped)
        db.commit()


def run_pending_once() -> bool:
    """Process one queued job synchronously (used by tests and the worker loop)."""
    job_id = claim_next()
    if job_id is None:
        return False
    try:
        process_job(job_id)
    except Exception:  # noqa: BLE001
        log.exception("Job %d crashed", job_id)
        with SessionLocal() as db:
            db.execute(update(models.Job).where(models.Job.id == job_id)
                       .values(status=JobStatus.FAILED, finished_at=utcnow()))
            db.commit()
    return True


class JobWorker:
    def __init__(self, poll_seconds: float = 2.0):
        self.poll_seconds = poll_seconds
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="indopsyche-job-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _loop(self) -> None:
        log.info("Job worker started")
        last_stale_check = 0.0
        import time
        while not self._stop.is_set():
            try:
                if time.monotonic() - last_stale_check > 60:
                    requeue_stale()
                    last_stale_check = time.monotonic()
                if run_pending_once():
                    continue
            except Exception:  # noqa: BLE001 - keep the worker alive (e.g. transient DB errors)
                log.exception("Job worker iteration failed")
            self._stop.wait(self.poll_seconds)

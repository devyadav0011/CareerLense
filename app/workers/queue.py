from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Optional

from ..models import BackgroundJob, db


TASK_HANDLERS: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]] = {}


def register_task(task_type: str):
    def wrapper(fn):
        TASK_HANDLERS[task_type] = fn
        return fn
    return wrapper


def enqueue_job(task_type: str, payload: Optional[Dict[str, Any]] = None, delay_seconds: int = 0) -> BackgroundJob:
    run_at = datetime.now(timezone.utc) + timedelta(seconds=delay_seconds)
    job = BackgroundJob(
        task_type=task_type,
        payload_json=payload or {},
        status='queued',
        run_after=run_at,
    )
    db.session.add(job)
    db.session.commit()
    return job


def process_pending_jobs(limit: int = 20) -> Dict[str, int]:
    now = datetime.now(timezone.utc)
    queued = (
        BackgroundJob.query.filter(
            BackgroundJob.status == 'queued',
            BackgroundJob.run_after <= now,
        )
        .order_by(BackgroundJob.created_at.asc())
        .limit(limit)
        .all()
    )
    processed = failed = dead = 0
    for job in queued:
        handler = TASK_HANDLERS.get(job.task_type)
        if not handler:
            job.status = 'dead'
            job.last_error = f'No registered handler for task_type={job.task_type}'
            dead += 1
            continue

        job.status = 'running'
        job.attempts += 1
        db.session.commit()

        try:
            res = handler(job.payload_json or {})
            job.status = 'completed'
            job.result_json = res
            job.finished_at = datetime.now(timezone.utc)
            processed += 1
        except Exception as exc:
            job.last_error = str(exc)[:1000]
            if job.attempts >= job.max_attempts:
                job.status = 'dead'
                dead += 1
            else:
                # Exponential backoff retry
                backoff = 30 * (2 ** (job.attempts - 1))
                job.status = 'queued'
                job.run_after = datetime.now(timezone.utc) + timedelta(seconds=backoff)
                failed += 1
        db.session.commit()

    return {'processed': processed, 'retried': failed, 'dead': dead}

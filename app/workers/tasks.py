from typing import Any, Dict

from ..models import JobSource, db
from ..services.autopilot_engine import AutopilotEngine
from ..services.job_ingestion import JobIngestionService
from .queue import register_task


@register_task('sync_job_source')
def task_sync_job_source(payload: Dict[str, Any]) -> Dict[str, Any]:
    source_id = payload.get('source_id')
    source = db.session.get(JobSource, source_id) if source_id else None
    if not source or not source.is_active:
        return {'skipped': True}

    cfg = source.config_json or {}
    if source.source_type == 'greenhouse':
        res = JobIngestionService.sync_greenhouse_board(cfg.get('board_token', ''), source=source)
    elif source.source_type == 'lever':
        res = JobIngestionService.sync_lever_board(cfg.get('company_slug', ''), source=source)
    else:
        res = {'created': 0, 'updated': 0}

    source.sync_status = 'ok'
    source.last_error = None
    db.session.commit()
    return res


@register_task('expire_stale_jobs')
def task_expire_stale_jobs(payload: Dict[str, Any]) -> Dict[str, Any]:
    expired = JobIngestionService.expire_stale_jobs()
    return {'expired_count': expired}


@register_task('run_autopilot_user')
def task_run_autopilot_user(payload: Dict[str, Any]) -> Dict[str, Any]:
    uid = payload.get('user_id')
    if not uid:
        return {'error': 'missing user_id'}
    return AutopilotEngine.run_autopilot_cycle(int(uid))

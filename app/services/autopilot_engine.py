import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from ..models import (
    APPLICATION_STATES,
    Application,
    ApplicationAnswer,
    ApplicationApproval,
    ApplicationDocument,
    ApplicationEvent,
    AutopilotRun,
    AutopilotSetting,
    Job,
    Notification,
    Resume,
    ResumeVersion,
    User,
    UserConsent,
    UserPreference,
    UserProfile,
    db,
)
from .job_matcher import JobMatcher
from .resume_tailor import ResumeTailorService
from .writing_tools import WritingToolsService


STATE_TO_KANBAN = {
    'discovered': 'Saved',
    'matched': 'Saved',
    'preparing': 'Preparing',
    'awaiting_information': 'Preparing',
    'awaiting_approval': 'Preparing',
    'queued': 'Preparing',
    'submitting': 'Preparing',
    'manual_action_required': 'Preparing',
    'submission_uncertain': 'Applied',
    'submitted': 'Applied',
    'failed': 'Preparing',
    'interview_scheduled': 'Interview',
    'offer_received': 'Offer',
    'rejected': 'Rejected',
    'accepted': 'Accepted',
    'withdrawn': 'Rejected',
}


class AutopilotEngine:
    """
    Deterministic, user-controlled 16-state Application & AI Auto Apply Engine.
    - Requires explicit opt-in before Autopilot activation.
    - Deduplicates using unique idempotency keys.
    - Never fabricates answers or marks an external URL 'submitted' without real receipt.
    """

    @classmethod
    def compute_idempotency_key(cls, user_id: int, job_id: Optional[int], job_url: Optional[str]) -> str:
        raw = f'{user_id}:{job_id or "ext"}:{(job_url or "").strip().lower()}'
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:40]

    @classmethod
    def transition_state(cls, app_obj: Application, new_state: str, actor: str = 'system', message: str = '', metadata: Optional[dict] = None) -> Application:
        if new_state not in APPLICATION_STATES:
            raise ValueError(f'Invalid application state: {new_state}')
        prev = app_obj.state
        app_obj.state = new_state
        app_obj.kanban_column = STATE_TO_KANBAN.get(new_state, app_obj.kanban_column)
        db.session.add(ApplicationEvent(
            application_id=app_obj.id,
            from_state=prev,
            to_state=new_state,
            actor=actor,
            message=message,
            metadata_json=metadata or {},
        ))
        db.session.commit()
        return app_obj

    @classmethod
    def get_or_create_settings(cls, user_id: int) -> AutopilotSetting:
        cfg = AutopilotSetting.query.filter_by(user_id=user_id).first()
        if not cfg:
            cfg = AutopilotSetting(user_id=user_id, target_roles_json=[], employment_types_json=['full_time', 'internship'])
            db.session.add(cfg)
            db.session.commit()
        return cfg

    @classmethod
    def opt_in_and_start(cls, user_id: int, confirm_opt_in: bool = False) -> AutopilotSetting:
        cfg = cls.get_or_create_settings(user_id)
        if not cfg.opt_in_confirmed and not confirm_opt_in:
            raise ValueError('Explicit user opt-in confirmation is required before enabling AI Autopilot.')
        if confirm_opt_in:
            cfg.opt_in_confirmed = True
            cfg.opt_in_at = datetime.now(timezone.utc)
            db.session.add(UserConsent(
                user_id=user_id,
                consent_type='autopilot',
                granted=True,
                scope_json={'mode': cfg.mode, 'max_per_day': cfg.max_per_day},
                granted_at=datetime.now(timezone.utc),
            ))
        cfg.is_enabled = True
        cfg.status = 'running'
        db.session.commit()
        return cfg

    @classmethod
    def pause_or_stop(cls, user_id: int, action: str = 'pause') -> AutopilotSetting:
        cfg = cls.get_or_create_settings(user_id)
        if action == 'stop':
            cfg.is_enabled = False
            cfg.status = 'stopped'
        elif action == 'revoke':
            cfg.is_enabled = False
            cfg.status = 'stopped'
            cfg.opt_in_confirmed = False
            db.session.add(UserConsent(
                user_id=user_id,
                consent_type='autopilot',
                granted=False,
                revoked_at=datetime.now(timezone.utc),
            ))
        else:
            cfg.status = 'paused'
        db.session.commit()
        return cfg

    @classmethod
    def prepare_application(
        cls,
        user_id: int,
        job: Optional[Job] = None,
        job_title: Optional[str] = None,
        company_name: Optional[str] = None,
        job_url: Optional[str] = None,
        job_description: Optional[str] = None,
        mode: str = 'smart',
        resume_id: Optional[int] = None,
        provided_answers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        title = (job.title if job else job_title) or 'Target Role'
        company = (job.company_name if job else company_name) or 'Company'
        url = (job.apply_url if job else job_url) or ''
        desc = (job.description if job else job_description) or ''

        idem_key = cls.compute_idempotency_key(user_id, job.id if job else None, url)
        existing = Application.query.filter_by(idempotency_key=idem_key).first()
        if existing:
            return {
                'duplicate': True,
                'application': existing.to_dict(),
                'message': 'An application record already exists for this opportunity (deduplicated).',
            }

        # Load user resume & Smart Profile
        resume_obj = Resume.query.filter_by(id=resume_id, user_id=user_id).first() if resume_id else Resume.query.filter_by(user_id=user_id).order_by(Resume.is_primary.desc(), Resume.updated_at.desc()).first()
        resume_data = (resume_obj.structured_data if resume_obj else {}) or {}
        raw_text = (resume_obj.raw_text if resume_obj else '') or ''

        profile = UserProfile.query.filter_by(user_id=user_id).first()
        prefs = UserPreference.query.filter_by(user_id=user_id).first()
        user = db.session.get(User, user_id)

        # Compatibility & eligibility
        compat = None
        if job:
            compat = JobMatcher.match_profile_to_job(
                resume_data=resume_data,
                profile=profile.to_dict() if profile else {},
                preferences=prefs.to_dict() if prefs else {},
                job_dict=job.to_dict(),
            )
            compat_score = compat['overall_score']
        else:
            compat_score = 75

        app_obj = Application(
            user_id=user_id,
            job_id=job.id if job else None,
            resume_id=resume_obj.id if resume_obj else None,
            job_title=title,
            company_name=company,
            job_url=url,
            job_description_snapshot=desc[:10000],
            mode=mode if mode in ('manual', 'smart', 'autopilot') else 'smart',
            state='preparing',
            kanban_column='Preparing',
            compatibility_score=compat_score,
            idempotency_key=idem_key,
        )
        db.session.add(app_obj)
        db.session.flush()

        # Generate tailored resume version if resume exists and JD is >= 20 chars
        if resume_obj and len(desc.strip()) >= 20:
            try:
                tailored = ResumeTailorService.tailor(resume_data, raw_text, desc, job_title=title, user_id=user_id)
                next_ver = (ResumeVersion.query.filter_by(resume_id=resume_obj.id).count() or 0) + 1
                rv = ResumeVersion(
                    resume_id=resume_obj.id,
                    version_number=next_ver,
                    label=f'Tailored for {title} @ {company}',
                    target_job_id=job.id if job else None,
                    structured_data=tailored['tailored_data'],
                    raw_text=raw_text,
                    diff_summary_json={'changes': tailored['changes']},
                    created_by_ai=True,
                )
                db.session.add(rv)
                db.session.flush()
                app_obj.resume_version_id = rv.id
                db.session.add(ApplicationDocument(
                    application_id=app_obj.id,
                    doc_type='tailored_resume',
                    title=rv.label,
                    content_json=tailored['tailored_data'],
                ))
            except Exception:
                pass

        # Generate Cover Letter
        cl_res = WritingToolsService.generate(
            tool_type='cover_letter',
            resume_data=resume_data,
            job_description=desc,
            job_title=title,
            company_name=company,
            user_id=user_id,
        )
        db.session.add(ApplicationDocument(
            application_id=app_obj.id,
            doc_type='cover_letter',
            title=f'Cover Letter — {title} @ {company}',
            content_text=cl_res['content'],
        ))

        # Populate standard & custom questions strictly from verified data (never invent!)
        provided = provided_answers or {}
        pi = resume_data.get('personal_info', {})
        standard_q = [
            ('full_name', 'Full Name', (profile.full_name if profile else None) or pi.get('full_name') or (user.name if user else '')),
            ('email', 'Email Address', pi.get('email') or (user.email if user else '')),
            ('phone', 'Phone Number', (profile.phone if profile else None) or pi.get('phone') or ''),
            ('work_authorization', 'Work Authorization / Legal Right to Work', profile.work_authorization if profile else ''),
            ('notice_period', 'Notice Period / Availability', (profile.notice_period or profile.availability) if profile else ''),
        ]
        if job and job.custom_questions_json:
            for idx, qtxt in enumerate(job.custom_questions_json):
                qkey = f'custom_{idx}'
                standard_q.append((qkey, str(qtxt), provided.get(qkey, '')))

        missing_required = []
        for qkey, qtext, val in standard_q:
            final_val = (provided.get(qkey) or val or '').strip()
            needs_human = not bool(final_val) or qkey == 'work_authorization'
            if not final_val:
                missing_required.append(qtext)
            db.session.add(ApplicationAnswer(
                application_id=app_obj.id,
                question_key=qkey,
                question_text=qtext,
                answer_text=final_val or None,
                source='user_input' if qkey in provided else ('profile' if final_val else 'missing'),
                requires_human_input=needs_human,
            ))

        db.session.commit()

        if missing_required:
            cls.transition_state(app_obj, 'awaiting_information', actor='system', message=f'Missing verified answers: {", ".join(missing_required)}')
        else:
            cls.transition_state(app_obj, 'awaiting_approval', actor='system', message='Application package ready for review.')
            db.session.add(ApplicationApproval(application_id=app_obj.id, user_id=user_id, status='pending'))
            db.session.commit()

        return {
            'duplicate': False,
            'application': app_obj.to_dict(),
            'missing_information': missing_required,
            'compatibility': compat,
        }

    @classmethod
    def submit_application(cls, application_id: int, user_id: int, approved_by_user: bool = False) -> Dict[str, Any]:
        app_obj = Application.query.filter_by(id=application_id, user_id=user_id).first()
        if not app_obj:
            raise ValueError('Application not found.')

        if app_obj.state == 'submitted':
            return {'already_submitted': True, 'application': app_obj.to_dict()}

        # Check missing answers
        missing = ApplicationAnswer.query.filter_by(application_id=app_obj.id, answer_text=None).count()
        if missing > 0:
            cls.transition_state(app_obj, 'awaiting_information', actor='system', message='Cannot submit until required candidate answers are confirmed.')
            return {'submitted': False, 'reason': 'awaiting_information', 'application': app_obj.to_dict()}

        job = db.session.get(Job, app_obj.job_id) if app_obj.job_id else None
        is_authorized_direct = bool(job and job.direct_apply_enabled)

        if app_obj.mode == 'autopilot':
            cfg = cls.get_or_create_settings(user_id)
            if not cfg.opt_in_confirmed:
                raise PermissionError('Autopilot authorization has been revoked or not opted in.')
            if cfg.require_approval and not approved_by_user:
                cls.transition_state(app_obj, 'awaiting_approval', actor='system', message='Requires user approval prior to submission.')
                return {'submitted': False, 'reason': 'awaiting_approval', 'application': app_obj.to_dict()}

        # Check rate limits for day/week
        cfg = cls.get_or_create_settings(user_id)
        day_ago = datetime.now(timezone.utc) - timedelta(days=1)
        sent_today = Application.query.filter(
            Application.user_id == user_id,
            Application.state == 'submitted',
            Application.submitted_at >= day_ago,
        ).count()
        if sent_today >= cfg.max_per_day:
            cls.transition_state(app_obj, 'queued', actor='system', message=f'Daily application cap ({cfg.max_per_day}/day) reached; queued.')
            return {'submitted': False, 'reason': 'daily_cap_reached', 'application': app_obj.to_dict()}

        cls.transition_state(app_obj, 'submitting', actor='user' if approved_by_user else 'autopilot', message='Processing submission.')

        if is_authorized_direct:
            now = datetime.now(timezone.utc)
            receipt_id = f'CL-RCPT-{app_obj.id}-{app_obj.idempotency_key[:8].upper()}'
            app_obj.submission_channel = 'careerlense_direct'
            app_obj.submitted_at = now
            app_obj.receipt_json = {
                'receipt_id': receipt_id,
                'channel': 'careerlense_direct',
                'timestamp': now.isoformat(),
                'job_id': app_obj.job_id,
                'resume_version_id': app_obj.resume_version_id,
            }
            cls.transition_state(app_obj, 'submitted', actor='system', message=f'Confirmed direct CareerLense submission ({receipt_id}).')
            db.session.add(Notification(
                user_id=user_id,
                event_type='application_submitted',
                title=f'Application Submitted: {app_obj.job_title}',
                body=f'Your application to {app_obj.company_name} was confirmed ({receipt_id}).',
                link_url='/applications',
            ))
            db.session.commit()
            return {'submitted': True, 'receipt': app_obj.receipt_json, 'application': app_obj.to_dict()}

        # External third-party job boards without an authorized submission API NEVER fake "submitted"
        cls.transition_state(
            app_obj,
            'manual_action_required',
            actor='system',
            message='External job site does not provide an authorized auto-submit API. Tailored package prepared for user submission.',
        )
        return {
            'submitted': False,
            'reason': 'manual_action_required',
            'apply_url': app_obj.job_url,
            'application': app_obj.to_dict(),
        }

    @classmethod
    def run_autopilot_cycle(cls, user_id: int) -> Dict[str, Any]:
        cfg = cls.get_or_create_settings(user_id)
        if not cfg.is_enabled or not cfg.opt_in_confirmed or cfg.status != 'running':
            raise PermissionError('Autopilot is not active or lacks explicit user opt-in.')

        run = AutopilotRun(user_id=user_id, status='running')
        db.session.add(run)
        db.session.flush()

        resume = Resume.query.filter_by(user_id=user_id).order_by(Resume.is_primary.desc(), Resume.updated_at.desc()).first()
        profile = UserProfile.query.filter_by(user_id=user_id).first()
        prefs = UserPreference.query.filter_by(user_id=user_id).first()
        resume_data = (resume.structured_data if resume else {}) or {}

        active_jobs = Job.query.filter_by(status='active', is_flagged=False).order_by(Job.posted_at.desc()).limit(40).all()
        run.discovered_count = len(active_jobs)

        excluded_co = {c.lower() for c in (cfg.excluded_companies_json or [])}
        excluded_titles = {t.lower() for t in (cfg.excluded_titles_json or [])}
        matched = prepared = submitted = manual_req = 0

        for job in active_jobs:
            if job.company_name.lower() in excluded_co:
                continue
            if any(et in job.title.lower() for et in excluded_titles):
                continue
            if cfg.remote_only and job.work_mode != 'remote':
                continue
            if cfg.paid_only and not job.is_paid:
                continue

            compat = JobMatcher.match_profile_to_job(
                resume_data,
                profile.to_dict() if profile else {},
                prefs.to_dict() if prefs else {},
                job.to_dict(),
            )
            if not compat['eligibility_passed'] or compat['overall_score'] < cfg.min_compatibility_score:
                continue
            matched += 1

            prep = cls.prepare_application(user_id=user_id, job=job, mode='autopilot', resume_id=resume.id if resume else None)
            if prep.get('duplicate'):
                continue
            prepared += 1

            app_id = prep['application']['id']
            if not cfg.require_approval and not prep.get('missing_information'):
                sub_res = cls.submit_application(app_id, user_id, approved_by_user=True)
                if sub_res.get('submitted'):
                    submitted += 1
                elif sub_res.get('reason') == 'manual_action_required':
                    manual_req += 1

        run.matched_count = matched
        run.prepared_count = prepared
        run.submitted_count = submitted
        run.manual_required_count = manual_req
        run.status = 'completed'
        run.finished_at = datetime.now(timezone.utc)
        db.session.commit()

        return {
            'run_id': run.id,
            'discovered': run.discovered_count,
            'matched': matched,
            'prepared': prepared,
            'submitted': submitted,
            'manual_action_required': manual_req,
        }

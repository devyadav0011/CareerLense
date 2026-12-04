import json
import os
import time
import uuid
from collections import OrderedDict
from flask import current_app, session

from .helpers import cleanup_old_files


class SessionStore:
    """
    Bounded, TTL-aware server-side session store for CareerLense.
    Prevents exceeding the 4KB cookie limit while ensuring stale files and
    in-memory caches expire cleanly.
    """
    _memory_cache: OrderedDict[str, dict] = OrderedDict()
    _MAX_CACHE_ENTRIES = 500
    _last_cleanup_ts = 0.0

    @classmethod
    def _get_storage_dir(cls) -> str:
        try:
            path = os.path.join(current_app.instance_path, 'sessions')
        except Exception:
            path = os.path.join(os.path.dirname(os.path.dirname(__file__)), '..', 'instance', 'sessions')
        os.makedirs(path, exist_ok=True)
        return path

    @classmethod
    def _ttl(cls) -> int:
        try:
            return int(current_app.config.get('SESSION_TTL_SECONDS', 86400))
        except Exception:
            return 86400

    @classmethod
    def _maybe_cleanup(cls) -> None:
        now = time.time()
        if now - cls._last_cleanup_ts < 300:
            return
        cls._last_cleanup_ts = now
        ttl = cls._ttl()
        try:
            cleanup_old_files(cls._get_storage_dir(), max_age_seconds=ttl)
            if current_app and current_app.config.get('UPLOAD_FOLDER'):
                cleanup_old_files(current_app.config['UPLOAD_FOLDER'], max_age_seconds=ttl)
        except Exception:
            pass

    @classmethod
    def _cache_put(cls, sid: str, data: dict) -> None:
        data['_updated_at'] = time.time()
        cls._memory_cache[sid] = data
        cls._memory_cache.move_to_end(sid)
        while len(cls._memory_cache) > cls._MAX_CACHE_ENTRIES:
            cls._memory_cache.popitem(last=False)

    @classmethod
    def get_sid(cls) -> str:
        sid = session.get('sid')
        if not sid:
            sid = uuid.uuid4().hex
            session['sid'] = sid
            session.modified = True
        return sid

    @classmethod
    def get_current_resume(cls):
        cls._maybe_cleanup()
        sid = session.get('sid')
        ttl = cls._ttl()
        now = time.time()
        if sid:
            if sid in cls._memory_cache:
                cached = cls._memory_cache[sid]
                if now - cached.get('_updated_at', now) <= ttl:
                    cls._memory_cache.move_to_end(sid)
                    return cached
                cls._memory_cache.pop(sid, None)

            filepath = os.path.join(cls._get_storage_dir(), f'{sid}.json')
            if os.path.exists(filepath):
                try:
                    if now - os.path.getmtime(filepath) > ttl:
                        os.remove(filepath)
                        return None
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        cls._cache_put(sid, data)
                        return data
                except Exception:
                    pass

        return session.get('current_resume')

    @classmethod
    def set_current_resume(cls, resume_dict: dict) -> None:
        sid = cls.get_sid()
        payload = dict(resume_dict)
        cls._cache_put(sid, payload)
        filepath = os.path.join(cls._get_storage_dir(), f'{sid}.json')
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(payload, f, ensure_ascii=False)
        except Exception:
            pass

    @classmethod
    def update_current_resume(cls, **kwargs) -> dict:
        curr = dict(cls.get_current_resume() or {})
        curr.update(kwargs)
        cls.set_current_resume(curr)
        return curr

    @classmethod
    def clear(cls) -> None:
        sid = session.get('sid')
        if sid:
            cls._memory_cache.pop(sid, None)
            try:
                filepath = os.path.join(cls._get_storage_dir(), f'{sid}.json')
                if os.path.exists(filepath):
                    os.remove(filepath)
            except Exception:
                pass
            session.pop('sid', None)
        session.pop('current_resume', None)
        session.modified = True

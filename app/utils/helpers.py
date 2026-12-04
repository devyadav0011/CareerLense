import os
import re
import time
from typing import Optional


def clean_text(text: Optional[str]) -> str:
    """Normalize whitespace and strip unprintable characters."""
    if not text:
        return ''
    text = re.sub(r'[\r\n]+', '\n', text)
    text = re.sub(r'[ \t\f\v]+', ' ', text)
    text = ''.join(ch for ch in text if ch == '\n' or ch == '\t' or ord(ch) >= 32)
    return text.strip()


def safe_remove_file(filepath: Optional[str]) -> bool:
    """Safely delete a file if it exists."""
    if not filepath or not os.path.isfile(filepath):
        return False
    try:
        os.remove(filepath)
        return True
    except Exception:
        return False


def cleanup_old_files(folder: str, max_age_seconds: int = 86400, exclude: tuple[str, ...] = ('.gitkeep',)) -> int:
    """Remove expired temporary files older than max_age_seconds."""
    if not folder or not os.path.isdir(folder):
        return 0
    now = time.time()
    removed = 0
    for name in os.listdir(folder):
        if name in exclude:
            continue
        fpath = os.path.join(folder, name)
        try:
            if os.path.isfile(fpath) and (now - os.path.getmtime(fpath)) > max_age_seconds:
                os.remove(fpath)
                removed += 1
        except OSError:
            pass
    return removed


def slugify(text: str, max_len: int = 80) -> str:
    s = re.sub(r'[^a-zA-Z0-9\s-]', '', (text or '').lower()).strip()
    s = re.sub(r'[\s_-]+', '-', s)
    return s[:max_len].strip('-') or 'item'

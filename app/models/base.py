from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def get_utc_now():
    return datetime.now(timezone.utc)

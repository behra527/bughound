"""Read admin-saved settings without requiring a request session."""

from sqlalchemy.orm import Session

from app.core.config import settings


def read_system_setting(key: str, db: Session | None = None) -> str:
    """Return a stored setting, or an empty string when it is unavailable."""

    try:
        from app.models import SystemSetting

        if db is not None:
            row = db.get(SystemSetting, key)
            if row is not None and row.value and str(row.value).strip():
                return str(row.value).strip()
            return ""

        if not settings.database_url:
            return ""

        from app.db import get_session_factory

        with get_session_factory()() as session:
            row = session.get(SystemSetting, key)
            if row is not None and row.value and str(row.value).strip():
                return str(row.value).strip()
            return ""
    except Exception:
        return ""

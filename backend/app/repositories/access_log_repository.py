"""Data-access layer for URLAccessLog. No business logic lives here."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.url_access_log import URLAccessLog


def create(db: Session, *, short_code: str, referrer: str | None, user_agent: str | None) -> URLAccessLog:
    log = URLAccessLog(short_code=short_code, referrer=referrer, user_agent=user_agent)
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def count_by_short_code(db: Session, short_code: str) -> int:
    stmt = select(func.count()).select_from(URLAccessLog).where(URLAccessLog.short_code == short_code)
    return db.execute(stmt).scalar_one()


def get_recent(db: Session, short_code: str, limit: int) -> list[URLAccessLog]:
    # id as a secondary sort key: accessed_at alone ties under bursty
    # traffic (multiple clicks within the same second), which would make
    # "most recent first" non-deterministic.
    stmt = (
        select(URLAccessLog)
        .where(URLAccessLog.short_code == short_code)
        .order_by(URLAccessLog.accessed_at.desc(), URLAccessLog.id.desc())
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().all())

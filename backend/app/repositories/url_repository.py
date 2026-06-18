"""Data-access layer for the URL model. No business logic lives here."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.url import URL


def get_by_short_code(db: Session, short_code: str) -> URL | None:
    stmt = select(URL).where(URL.short_code == short_code)
    return db.execute(stmt).scalar_one_or_none()


def exists_by_short_code(db: Session, short_code: str) -> bool:
    stmt = select(URL.id).where(URL.short_code == short_code)
    return db.execute(stmt).scalar_one_or_none() is not None


def create(
    db: Session,
    *,
    short_code: str,
    original_url: str,
    custom_alias: str | None,
    expires_at: datetime | None,
    owner_id: int | None = None,
) -> URL:
    url = URL(
        short_code=short_code,
        original_url=original_url,
        custom_alias=custom_alias,
        expires_at=expires_at,
        owner_id=owner_id,
        is_custom_alias=custom_alias is not None,
    )
    db.add(url)
    db.commit()
    db.refresh(url)
    return url

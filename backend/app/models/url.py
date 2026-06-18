"""SQLAlchemy model for shortened URLs."""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class URL(Base):
    __tablename__ = "urls"
    __table_args__ = (Index("ix_urls_owner_created", "owner_id", "created_at", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    click_count: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0", nullable=False)
    is_custom_alias: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)

    # The actual lookup key used by GET /{short_code}. Always populated —
    # either a randomly generated base62 code or the caller's custom alias.
    short_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)

    # Set only when the caller supplied ?custom_alias; kept alongside
    # short_code (which equals it in that case) purely as a record of
    # caller intent, e.g. for analytics/audit — not used for lookups.
    custom_alias: Mapped[str | None] = mapped_column(String(64), nullable=True)

    original_url: Mapped[str] = mapped_column(String(2048), nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true", nullable=False)

    def __repr__(self) -> str:
        return f"<URL short_code={self.short_code!r} original_url={self.original_url!r}>"

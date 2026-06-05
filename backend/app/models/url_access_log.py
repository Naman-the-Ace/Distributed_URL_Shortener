"""SQLAlchemy model for per-redirect click tracking."""

from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class URLAccessLog(Base):
    __tablename__ = "url_access_logs"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Referenced by value, not a foreign key to urls.id: click tracking is
    # written from a background task that only has the short_code from the
    # request path (see url_service.record_click), and there's currently no
    # delete flow that could leave this pointing at nothing.
    short_code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)

    accessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    referrer: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)

    def __repr__(self) -> str:
        return f"<URLAccessLog short_code={self.short_code!r} accessed_at={self.accessed_at!r}>"

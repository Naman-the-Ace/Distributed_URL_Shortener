"""Redis Streams publisher with PostgreSQL outbox fallback."""

import hashlib
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.metrics import ANALYTICS_EVENTS
from app.models.analytics import AnalyticsOutbox
from app.models.url import URL


def publish_click(
    db: Session,
    redis_client: Redis,
    url_id: int,
    short_code: str,
    referrer: str | None,
    user_agent: str | None,
    client_ip: str = "unknown",
) -> str:
    if not url_id:
        url = db.query(URL).filter(URL.short_code == short_code).first()
        if not url:
            return ""
        url_id = url.id
    try:
        host = urlsplit(referrer).hostname if referrer else None
    except ValueError:
        host = None
    event = {
        "event_id": str(uuid.uuid4()),
        "url_id": str(url_id),
        "short_code": short_code,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "referrer": (referrer or "")[:2048],
        "referrer_host": (host or "")[:255],
        "user_agent": (user_agent or "")[:1024],
        "ip_hash": hashlib.sha256(f"lattice:{client_ip}".encode()).hexdigest(),
    }
    try:
        redis_client.xadd(get_settings().ANALYTICS_STREAM, event)  # type: ignore[arg-type]
        ANALYTICS_EVENTS.labels(stage="publish", result="stream").inc()
        return event["event_id"]
    except RedisError:
        pass
    try:
        db.add(
            AnalyticsOutbox(
                event_id=uuid.UUID(event["event_id"]),
                url_id=url_id,
                payload=event,
                attempts=1,
                last_error="Redis publication failed",
            )
        )
        db.commit()
        ANALYTICS_EVENTS.labels(stage="publish", result="outbox").inc()
    except Exception:
        db.rollback()
        ANALYTICS_EVENTS.labels(stage="publish", result="dropped").inc()
    return event["event_id"]

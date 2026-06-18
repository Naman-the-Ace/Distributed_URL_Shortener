"""Dedicated at-least-once Redis Streams analytics consumer."""

import logging
import time
import uuid
from datetime import datetime, timezone

from redis.exceptions import RedisError, ResponseError
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.metrics import ANALYTICS_EVENTS
from app.core.redis_client import create_sync_redis_client
from app.models.analytics import AnalyticsOutbox, ClickEvent
from app.models.url import URL
from app.models.url_access_log import URLAccessLog

logger = logging.getLogger("lattice.analytics")
settings = get_settings()


def process_event(db, event: dict) -> bool:
    event_id = uuid.UUID(event["event_id"])
    if db.scalar(select(ClickEvent).where(ClickEvent.event_id == event_id)):
        ANALYTICS_EVENTS.labels(stage="consume", result="duplicate").inc()
        return True
    url = db.get(URL, int(event["url_id"]))
    if url is None:
        ANALYTICS_EVENTS.labels(stage="consume", result="orphan").inc()
        return True
    occurred = datetime.fromisoformat(event["occurred_at"])
    db.add(
        ClickEvent(
            event_id=event_id,
            url_id=url.id,
            occurred_at=occurred,
            referrer=event.get("referrer") or None,
            referrer_host=event.get("referrer_host") or None,
            user_agent=event.get("user_agent") or None,
            ip_hash=event.get("ip_hash"),
        )
    )
    # Keep the legacy analytics API accurate while clients migrate.
    db.add(
        URLAccessLog(
            short_code=url.short_code,
            accessed_at=occurred,
            referrer=(event.get("referrer") or None),
            user_agent=(event.get("user_agent") or "")[:512] or None,
        )
    )
    url.click_count = (url.click_count or 0) + 1
    db.commit()
    ANALYTICS_EVENTS.labels(stage="consume", result="stored").inc()
    return True


def ensure_group(redis_client) -> None:
    try:
        redis_client.xgroup_create(settings.ANALYTICS_STREAM, settings.ANALYTICS_CONSUMER_GROUP, id="0", mkstream=True)
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


def relay_outbox(db, redis_client) -> None:
    pending = db.query(AnalyticsOutbox).filter(AnalyticsOutbox.published_at.is_(None)).limit(100).all()
    for item in pending:
        try:
            redis_client.xadd(settings.ANALYTICS_STREAM, item.payload)
            item.published_at = datetime.now(timezone.utc)
            ANALYTICS_EVENTS.labels(stage="relay", result="published").inc()
        except RedisError as exc:
            item.attempts += 1
            item.last_error = str(exc)[:1000]
    db.commit()


def run() -> None:
    redis_client = create_sync_redis_client()
    consumer = f"worker-{uuid.uuid4()}"
    deliveries: dict[str, int] = {}
    while True:
        db = SessionLocal()
        try:
            ensure_group(redis_client)
            relay_outbox(db, redis_client)
            batches = redis_client.xreadgroup(
                settings.ANALYTICS_CONSUMER_GROUP, consumer, {settings.ANALYTICS_STREAM: ">"}, count=25, block=2000
            )
            for _, messages in batches or []:  # type: ignore[union-attr]
                for message_id, event in messages:
                    try:
                        process_event(db, event)
                    except Exception as exc:
                        db.rollback()
                        deliveries[message_id] = deliveries.get(message_id, 0) + 1
                        if deliveries[message_id] >= settings.ANALYTICS_MAX_DELIVERIES:
                            redis_client.xadd(
                                settings.ANALYTICS_DEAD_LETTER_STREAM,
                                {**event, "error": str(exc)[:1000], "delivery_count": deliveries[message_id]},
                            )
                            redis_client.xack(settings.ANALYTICS_STREAM, settings.ANALYTICS_CONSUMER_GROUP, message_id)
                            ANALYTICS_EVENTS.labels(stage="consume", result="dead_letter").inc()
                        continue
                    redis_client.xack(settings.ANALYTICS_STREAM, settings.ANALYTICS_CONSUMER_GROUP, message_id)
                    deliveries.pop(message_id, None)
        except RedisError:
            logger.error("Analytics Redis unavailable; retrying", exc_info=True)
            time.sleep(1)
        finally:
            db.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()

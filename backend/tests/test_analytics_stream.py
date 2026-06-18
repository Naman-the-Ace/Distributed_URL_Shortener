"""Durable stream publication and idempotent worker transaction tests."""

import uuid
from datetime import datetime, timezone

from redis.exceptions import RedisError

from app.models.analytics import AnalyticsOutbox, ClickEvent
from app.models.url import URL
from app.models.url_access_log import URLAccessLog
from app.services.analytics_publisher import publish_click
from app.workers.analytics import process_event


def make_url(db_session):
    url = URL(short_code="stream-link", original_url="https://example.com", is_active=True)
    db_session.add(url)
    db_session.commit()
    db_session.refresh(url)
    return url


def make_event(url):
    return {
        "event_id": str(uuid.uuid4()),
        "url_id": str(url.id),
        "short_code": url.short_code,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "referrer": "https://news.ycombinator.com/item",
        "referrer_host": "news.ycombinator.com",
        "user_agent": "Firefox",
        "ip_hash": "abc",
    }


def test_stream_publish_and_duplicate_event_has_single_effect(db_session, fake_sync_redis):
    url = make_url(db_session)
    event_id = publish_click(
        db_session, fake_sync_redis, url.id, url.short_code, "https://example.org/ref", "pytest", "127.0.0.1"
    )
    assert event_id
    assert fake_sync_redis.xlen("analytics:clicks") == 1
    _, messages = fake_sync_redis.xrange("analytics:clicks")[0]
    process_event(db_session, messages)
    process_event(db_session, messages)
    assert db_session.query(ClickEvent).count() == 1
    assert db_session.query(URLAccessLog).count() == 1
    db_session.refresh(url)
    assert url.click_count == 1


def test_failed_stream_publication_uses_postgres_outbox(db_session):
    class BrokenRedis:
        def xadd(self, *args):
            raise RedisError("offline")

    url = make_url(db_session)
    event_id = publish_click(db_session, BrokenRedis(), url.id, url.short_code, None, "pytest")
    assert event_id
    outbox = db_session.query(AnalyticsOutbox).one()
    assert str(outbox.event_id) == event_id
    assert outbox.published_at is None


def test_worker_ack_semantics_allow_orphan_cleanup(db_session):
    event = make_event(make_url(db_session))
    event["url_id"] = "999999"
    assert process_event(db_session, event) is True
    assert db_session.query(ClickEvent).count() == 0

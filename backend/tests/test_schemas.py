from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.schemas import url as url_schema
from app.schemas.url import URLCreateRequest


def test_accepts_valid_url_with_no_optional_fields():
    req = URLCreateRequest(original_url="https://example.com/path")
    assert str(req.original_url).startswith("https://example.com/path")
    assert req.custom_alias is None
    assert req.expires_at is None


@pytest.mark.parametrize("bad_url", ["not-a-url", "ftp://example.com", "", "   "])
def test_rejects_invalid_url(bad_url):
    with pytest.raises(ValidationError):
        URLCreateRequest(original_url=bad_url)


def test_rejects_url_over_max_length(monkeypatch):
    monkeypatch.setattr(url_schema.settings, "MAX_URL_LENGTH", 30)
    long_url = "https://example.com/" + "a" * 40
    with pytest.raises(ValidationError):
        URLCreateRequest(original_url=long_url)


def test_accepts_url_at_exactly_max_length(monkeypatch):
    monkeypatch.setattr(url_schema.settings, "MAX_URL_LENGTH", 2048)
    req = URLCreateRequest(original_url="https://example.com/path")
    assert req is not None


@pytest.mark.parametrize("alias", ["ab", "a" * 33, "bad alias", "bad!alias", "bad/alias"])
def test_rejects_invalid_custom_alias(alias):
    with pytest.raises(ValidationError):
        URLCreateRequest(original_url="https://example.com", custom_alias=alias)


@pytest.mark.parametrize("alias", ["my-alias_1", "abc", "A" * 32, "under_score", "dash-dash"])
def test_accepts_valid_custom_alias(alias):
    req = URLCreateRequest(original_url="https://example.com", custom_alias=alias)
    assert req.custom_alias == alias


@pytest.mark.parametrize(
    "reserved", ["shorten", "health", "docs", "redoc", "openapi.json", "favicon.ico", "analytics", "SHORTEN", "Health"]
)
def test_rejects_reserved_alias_case_insensitively(reserved):
    with pytest.raises(ValidationError):
        URLCreateRequest(original_url="https://example.com", custom_alias=reserved)


def test_rejects_expiry_in_the_past():
    past = datetime.now(timezone.utc) - timedelta(days=1)
    with pytest.raises(ValidationError):
        URLCreateRequest(original_url="https://example.com", expires_at=past)


def test_accepts_expiry_in_the_future():
    future = datetime.now(timezone.utc) + timedelta(days=1)
    req = URLCreateRequest(original_url="https://example.com", expires_at=future)
    assert req.expires_at == future


def test_naive_expiry_is_treated_as_utc_if_still_in_the_future():
    naive_future = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1)
    req = URLCreateRequest(original_url="https://example.com", expires_at=naive_future)
    assert req.expires_at.tzinfo is not None


def test_explicit_none_expiry_is_accepted():
    req = URLCreateRequest(original_url="https://example.com", expires_at=None)
    assert req.expires_at is None


def test_naive_expiry_in_the_past_is_still_rejected():
    naive_past = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=1)
    with pytest.raises(ValidationError):
        URLCreateRequest(original_url="https://example.com", expires_at=naive_past)

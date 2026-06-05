"""Tests for app.core.config.Settings, focused on the DATABASE_URL scheme
normalization - the part with actual logic, as opposed to the rest of
Settings, which is just declarative field/default wiring already exercised
indirectly by every other test importing app.main.
"""

from app.core.config import Settings


def test_rewrites_bare_postgres_scheme_to_psycopg2():
    settings = Settings(DATABASE_URL="postgres://user:pw@host:5432/db")
    assert settings.DATABASE_URL == "postgresql+psycopg2://user:pw@host:5432/db"


def test_rewrites_bare_postgresql_scheme_to_psycopg2():
    settings = Settings(DATABASE_URL="postgresql://user:pw@host:5432/db")
    assert settings.DATABASE_URL == "postgresql+psycopg2://user:pw@host:5432/db"


def test_leaves_a_url_with_an_explicit_driver_unchanged():
    settings = Settings(DATABASE_URL="postgresql+psycopg2://user:pw@host:5432/db")
    assert settings.DATABASE_URL == "postgresql+psycopg2://user:pw@host:5432/db"


def test_leaves_a_non_postgres_url_unchanged():
    # Used by the test suite itself (see conftest.py) - never actually
    # connected to, but must round-trip untouched.
    settings = Settings(DATABASE_URL="sqlite:///:memory:")
    assert settings.DATABASE_URL == "sqlite:///:memory:"

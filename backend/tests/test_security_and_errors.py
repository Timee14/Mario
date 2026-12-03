"""Tests for global error JSON format, input validation, secret checks, and login rate limiting."""

import pytest
from fastapi.testclient import TestClient

from app.config import DEV_DEFAULT_SECRET, Settings
from app.rate_limit import login_rate_limiter


def test_consistent_error_json_for_404_and_422(client: TestClient) -> None:
    """Verify 404 and 422 responses adhere to the unified error envelope."""
    res_404 = client.get("/nonexistent-endpoint")
    assert res_404.status_code == 404
    body_404 = res_404.json()
    assert "detail" in body_404
    assert body_404["error"]["code"] == "NOT_FOUND"
    assert body_404["error"]["status_code"] == 404

    res_422 = client.post(
        "/auth/register",
        json={"username": "x", "email": "not-an-email", "password": "123"},
    )
    assert res_422.status_code == 422
    body_422 = res_422.json()
    assert isinstance(body_422["detail"], str)
    assert body_422["error"]["code"] == "VALIDATION_ERROR"
    assert body_422["error"]["status_code"] == 422
    assert len(body_422["error"]["details"]) >= 2


def test_register_rejects_oversized_bcrypt_password(client: TestClient) -> None:
    """Verify passwords > 72 bytes are rejected cleanly by validation instead of raising 500."""
    res = client.post(
        "/auth/register",
        json={
            "username": "longpass_user",
            "email": "longpass@example.com",
            "password": "A" * 73,
        },
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_login_rate_limiting_and_malformed_json(client: TestClient) -> None:
    """Verify /auth/login handles malformed JSON safely and enforces rate limits."""
    # Malformed JSON -> 400 BAD_REQUEST instead of 500
    bad_json_res = client.post(
        "/auth/login",
        content="{bad-json",
        headers={"Content-Type": "application/json"},
    )
    assert bad_json_res.status_code == 400
    assert bad_json_res.json()["error"]["code"] == "BAD_REQUEST"

    # Exhaust remaining rate-limit quota (default max_requests=10, 1 already used above)
    for _ in range(login_rate_limiter.max_requests - 1):
        res = client.post("/auth/login", json={"username": "nobody", "password": "wrong"})
        assert res.status_code == 401

    # Next request must be rate limited with HTTP 429
    limited_res = client.post("/auth/login", json={"username": "nobody", "password": "wrong"})
    assert limited_res.status_code == 429
    assert "Retry-After" in limited_res.headers
    assert limited_res.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"


def test_production_rejects_default_secret_key() -> None:
    """Verify Settings validator refuses default dev SECRET_KEY in production."""
    with pytest.raises(ValueError, match="SECRET_KEY must be overridden"):
        Settings(ENVIRONMENT="production", SECRET_KEY=DEV_DEFAULT_SECRET)

    # Strong key succeeds in production
    prod_settings = Settings(ENVIRONMENT="production", SECRET_KEY="a-very-strong-random-production-secret-key")
    assert prod_settings.ENVIRONMENT == "production"


def test_neon_postgres_scheme_normalization() -> None:
    """Verify legacy postgres:// URLs are normalized to postgresql:// for SQLAlchemy 2.0."""
    s = Settings(DATABASE_URL="postgres://user:pass@ep-demo.neon.tech/neondb?sslmode=require")
    assert s.DATABASE_URL.startswith("postgresql://")


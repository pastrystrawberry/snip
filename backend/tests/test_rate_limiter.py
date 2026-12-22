"""Unit tests for Redis rate-limit decisions using a fake Redis eval method.

The tests cover disabled limits, request key/config construction, allowed and
rejected redirects, Retry-After calculation, and fail-closed Redis errors without
requiring a live Redis service.
"""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.rate_limiter import rate_limiter


def _request(client_host="127.0.0.1"):
    """Build a minimal Starlette request scope with a configurable client IP."""
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/abc1234",
        "headers": [],
        "client": (client_host, 12345) if client_host else None,
        "path_params": {"uid": "abc1234"},
    }
    return Request(scope)


def test_disabled_rate_limit_does_not_call_redis(monkeypatch):
    """A disabled URL bypasses Redis entirely."""
    def fail_if_called(*args, **kwargs):
        """Fail the test if a disabled limit unexpectedly calls Redis."""
        pytest.fail("Redis should not be called for a disabled rate limit")

    monkeypatch.setattr(rate_limiter.redis_client, "eval", fail_if_called)

    rate_limiter._check_rate_limit(
        SimpleNamespace(rate_limit_en=False),
        _request(),
    )


def test_allowed_request_uses_url_limits_and_client_ip(monkeypatch):
    """An enabled URL sends its configured window, quota, code, and IP to Redis."""
    calls = []

    def allow(*args):
        """Capture the Redis invocation while simulating an allowed request."""
        calls.append(args)
        return [1, 1, 0]

    monkeypatch.setattr(rate_limiter.redis_client, "eval", allow)
    url = SimpleNamespace(
        rate_limit_en=True,
        uid="abc1234",
        max_requests=3,
        rate_limit_window=60,
    )

    rate_limiter._check_rate_limit(url, _request("192.0.2.4"))

    assert len(calls) == 1
    assert calls[0][1:5] == (
        1,
        "rate_limit:abc1234:192.0.2.4",
        60000,
        3,
    )


def test_decorator_checks_limit_before_running_redirect(monkeypatch):
    """The decorator runs the limit check before invoking the wrapped handler."""
    calls = []
    monkeypatch.setattr(
        rate_limiter.redis_client,
        "eval",
        lambda *args: [1, 1, 0],
    )

    @rate_limiter.rate_limit()
    def redirect(url, request, db):
        """Record that the wrapped handler executes after the rate check."""
        calls.append("redirected")
        return "redirect response"

    result = redirect(
        SimpleNamespace(
            rate_limit_en=True,
            uid="abc1234",
            max_requests=3,
            rate_limit_window=60,
        ),
        _request(),
        None,
    )

    assert result == "redirect response"
    assert calls == ["redirected"]


def test_exceeded_limit_returns_retry_after(monkeypatch):
    """A denied Redis result becomes HTTP 429 with a rounded Retry-After value."""
    monkeypatch.setattr(
        rate_limiter.redis_client,
        "eval",
        lambda *args: [0, 3, 1500],
    )
    url = SimpleNamespace(
        rate_limit_en=True,
        uid="abc1234",
        max_requests=3,
        rate_limit_window=60,
    )

    with pytest.raises(HTTPException) as error:
        rate_limiter._check_rate_limit(url, _request())

    assert error.value.status_code == 429
    assert error.value.headers["Retry-After"] == "2"
    assert error.value.detail == {
        "message": "Rate limit exceeded",
        "retry_after": 2,
    }


def test_redis_failure_fails_closed(monkeypatch):
    """Redis errors block rate-limited redirects with HTTP 503 rather than bypassing."""
    def fail(*args):
        """Simulate a Redis connectivity failure for fail-closed behavior."""
        raise rate_limiter.redis.exceptions.ConnectionError("unavailable")

    monkeypatch.setattr(rate_limiter.redis_client, "eval", fail)
    url = SimpleNamespace(
        rate_limit_en=True,
        uid="abc1234",
        max_requests=3,
        rate_limit_window=60,
    )

    with pytest.raises(HTTPException) as error:
        rate_limiter._check_rate_limit(url, _request())

    assert error.value.status_code == 503

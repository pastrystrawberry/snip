"""Apply a Redis Lua sliding-window limit to public short-link redirects."""

import math
import os
import uuid
from collections.abc import Callable
from functools import wraps

import redis
from fastapi import HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from inspect import iscoroutinefunction

from app.models import URL


redis_client = redis.Redis.from_url(
    os.getenv("REDIS_URL", "redis://localhost:6379/0"),
    decode_responses=True,
    socket_connect_timeout=1,
    socket_timeout=1,
)

RATE_LIMIT_SCRIPT = """
local key = KEYS[1]
local window_ms = tonumber(ARGV[1])
local max_requests = tonumber(ARGV[2])
local request_id = ARGV[3]

local time = redis.call('TIME')
local now = (tonumber(time[1]) * 1000)
    + math.floor(tonumber(time[2]) / 1000)
local window_start = now - window_ms

redis.call('ZREMRANGEBYSCORE', key, '-inf', window_start)
local current = redis.call('ZCARD', key)

if current < max_requests then
    redis.call('ZADD', key, now, request_id)
    redis.call('PEXPIRE', key, window_ms)
    return {1, current + 1, 0}
end

local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
local retry_after_ms = tonumber(oldest[2]) + window_ms - now
return {0, current, retry_after_ms}
"""


def _check_rate_limit(url: URL, request: Request) -> None:
    """Apply the per-URL sliding window in Redis and fail closed on Redis errors."""
    if not url.rate_limit_en:
        return

    client_ip = request.client.host if request.client else "unknown"
    redis_key = f"rate_limit:{url.uid}:{client_ip}"

    try:
        allowed, _current, retry_ms = redis_client.eval(
            RATE_LIMIT_SCRIPT,
            1,
            redis_key,
            url.rate_limit_window * 1000,
            url.max_requests,
            uuid.uuid4().hex,
        )
    except redis.exceptions.RedisError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Rate limiting is temporarily unavailable",
        ) from exc

    if not int(allowed):
        retry_after = max(1, math.ceil(int(retry_ms) / 1000))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "message": "Rate limit exceeded",
                "retry_after": retry_after,
            },
            headers={"Retry-After": str(retry_after)},
        )


RedirectHandler = Callable[[URL, Request, Session], RedirectResponse]


def rate_limit():
    """Wrap redirect handlers so the Redis check runs before destination work."""
    def decorator(func):
        """Preserve sync/async handler shape while inserting the shared limit check."""
        if iscoroutinefunction(func):

            @wraps(func)
            async def async_wrapper(
                url: URL,
                request: Request,
                db: Session,
            ):
                """Await the original async handler only after the limit permits it."""
                _check_rate_limit(url, request)
                return await func(url, request, db)

            return async_wrapper

        @wraps(func)
        def sync_wrapper(
            url: URL,
            request: Request,
            db: Session,
        ):
            """Call the original sync handler only after the limit permits it."""
            _check_rate_limit(url, request)
            return func(url, request, db)

        return sync_wrapper

    return decorator
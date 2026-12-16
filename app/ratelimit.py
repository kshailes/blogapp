import logging

import redis

logger = logging.getLogger(__name__)


def hit(r: redis.Redis, key: str, limit: int, window_seconds: int) -> int | None:
    """Count one attempt for `key`.

    Returns None if allowed, or the seconds left in the window if blocked.
    If Redis is down, logs a warning and allows the attempt (fail open).
    """
    try:
        pipe = r.pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds, nx=True)
        count, _ = pipe.execute()
        if count > limit:
            return max(r.ttl(key), 1)

    except redis.RedisError as exc:
        logger.warning("Rate limit check failed for %s: %s", key, exc)
    return None

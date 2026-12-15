import functools
import logging

import redis

from app.config import get_settings

logger = logging.getLogger(__name__)


@functools.lru_cache
def get_redis() -> redis.Redis:
    return redis.Redis.from_url(
        get_settings().REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=0.5,
        socket_timeout=0.5,
    )


def post_key(post_id: int) -> str:
    return f"post:v1:{post_id}"


def cache_get(r: redis.Redis, key: str):
    try:
        return r.get(key)
    except redis.RedisError as exc:
        logger.warning("Cache read failed for %s: %s", key, exc)
        return None


def cache_set(r: redis.Redis, key: str, value: str, ttl: int) -> None:
    try:
        r.set(key, value, ex=ttl)
    except redis.RedisError as exc:
        logger.warning("Cache write failed for %s: %s", key, exc)


def cache_delete(r: redis.Redis, key: str) -> None:
    try:
        r.delete(key)
    except redis.RedisError as exc:
        logger.warning("Cache delete failed for %s: %s", key, exc)

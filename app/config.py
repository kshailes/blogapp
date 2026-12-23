import functools

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    DATABASE_URL: str
    SECRET_KEY: str = Field(min_length=32)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REDIS_URL: str = "redis://localhost:6379/0"
    POST_CACHE_TTL_SECONDS: int = 60
    LOGIN_MAX_PER_EMAIL: int = 5
    LOGIN_MAX_PER_IP: int = 100
    LOGIN_WINDOW_SECONDS: int = 900
    CELERY_BROKER_URL: str = "redis://localhost:6380/0"
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    MAIL_FROM: str = "Blog <no-reply@blog.local>"
    APP_BASE_URL: str = "http://localhost:3000"
    EMAIL_TOKEN_EXPIRE_HOURS: int = 24
    UNVERIFIED_USER_TTL_DAYS: int = 7


@functools.lru_cache
def get_settings():
    return Settings()

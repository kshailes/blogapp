import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.emails import send_email
from app.models import User
from app.security import create_email_token
from app.worker import celery_app

logger = logging.getLogger(__name__)
RETRYABLE = (OSError,)

EMAIL_RETRY = {
    "autoretry_for": RETRYABLE,
    "retry_backoff": 30,
    "retry_backoff_max": 600,
    "retry_jitter": True,
    "max_retries": 8,
}


def build_welcome_email(db: Session, user_id: int) -> tuple[str, str, str] | None:
    user = db.get(User, user_id)
    if user is None:
        return None
    body = f"Hi {user.name},\n\n welcome to blogs. Your blog is ready!"
    return (user.email, "Welcome to Blog", body)


@celery_app.task(
    autoretry_for=RETRYABLE,
    retry_backoff=30,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=5,
)
def send_welcome_email(user_id: int):
    """Send welcome email."""
    with SessionLocal() as db:
        email = build_welcome_email(db, user_id)
    if email is None:
        logger.warning("User %s does not exist.skipping email.", user_id)
        return
    send_email(*email)


def build_verification_email(db: Session, user_id: int) -> tuple[str, str, str] | None:
    user = db.get(User, user_id)
    if user is None or user.email_verified_at is not None:
        return None
    body = f"Hi {user.name},\n\n Please verify your email by clicking on this link.\n {get_settings().APP_BASE_URL}/verify-email?token={create_email_token(user.id)}"
    return (user.email, "Please verify your email", body)


@celery_app.task(
    **EMAIL_RETRY,
)
def send_verification_email(user_id: int):
    """Send verification email."""
    with SessionLocal() as db:
        email = build_verification_email(db, user_id)
        if email is None:
            logger.warning("User %s does not exist or verified.", user_id)
            return
        send_email(*email)


def delete_unverified(db: Session, now: datetime, batch_size: int = 500) -> int:
    cut_off_time = now - timedelta(days=get_settings().UNVERIFIED_USER_TTL_DAYS)
    total = 0
    while True:
        ids = (
            select(User.id)
            .where(
                User.role != "admin",
                User.created_at < cut_off_time,
                User.email_verified_at.is_(None),
            )
            .limit(batch_size)
        )
        result = db.execute(delete(User).where(User.id.in_(ids)))
        db.commit()
        deleted = result.rowcount
        total += deleted
        if deleted < batch_size:
            return total


@celery_app.task
def delete_unverified_email() -> None:
    with SessionLocal() as db:
        deleted = delete_unverified(db, datetime.now(UTC))
    logger.info("%s unverified emails deleted.", deleted)

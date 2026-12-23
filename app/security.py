from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.config import get_settings

password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def create_access_token(user_id: int) -> str:
    expire = datetime.now(UTC) + timedelta(
        minutes=get_settings().ACCESS_TOKEN_EXPIRE_MINUTES
    )
    return jwt.encode(
        {"sub": str(user_id), "type": "access", "exp": expire},
        get_settings().SECRET_KEY,
        algorithm=get_settings().ALGORITHM,
    )


def create_email_token(user_id: int) -> str:
    settings = get_settings()
    expire = datetime.now(UTC) + timedelta(hours=settings.EMAIL_TOKEN_EXPIRE_HOURS)
    return jwt.encode(
        {"sub": str(user_id), "type": "verify_email", "exp": expire},
        settings.SECRET_KEY,
        algorithm=get_settings().ALGORITHM,
    )


def decode_token(token: str, type: str) -> int | None:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        if type != payload.get("type"):
            return None
        return int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        return None

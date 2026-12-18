import logging
from typing import Annotated

import redis
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from kombu.exceptions import OperationalError
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cache import cache_delete, get_redis
from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.errors import err
from app.models import User
from app.ratelimit import hit
from app.schema import Token, UserCreate, UserRead, VerifyEmail
from app.security import (
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.tasks import send_verification_email, send_welcome_email

router = APIRouter(
    prefix="/auth",
    tags=["auth"],
    responses={
        401: err("Wrong email or password"),
        409: err("Email already registered"),
    },
)
DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
DUMMY_HASH = hash_password("754194909Z")
Cache = Annotated[redis.Redis, Depends(get_redis)]

logger = logging.getLogger(__name__)


@router.post("/register", response_model=UserRead, status_code=201)
def register(db: DbSession, payload: UserCreate):
    user = db.scalars(select(User).where(User.email == payload.email)).first()
    if user is not None:
        raise HTTPException(status_code=409, detail="User already exists")
    new_user = User(
        **payload.model_dump(exclude={"password"}),
        hashed_password=hash_password(payload.password),
    )
    db.add(new_user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="User already exists")
    db.refresh(new_user)
    queue_email(send_verification_email, new_user.id)
    return new_user


def queue_email(task, user_id: int):
    try:
        task.delay(user_id)
    except OperationalError as exc:
        logger.warning("Could not queue welcome email for user %s: %s", user_id, exc)


@router.post("/verify-email", response_model=UserRead)
def verify_email(payload: VerifyEmail, db: DbSession):
    user_id = decode_token(payload.token, "verify_email")
    try:
        user_id = int(user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Invalid or expired token")
    if user_id is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid or expired token",
        )
    result = db.execute(
        update(User)
        .where(User.id == user_id, User.email_verified_at.is_(None))
        .values(email_verified_at=func.now())
    )
    db.commit()
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="Invalid or expired token")
    if result.rowcount == 1:
        queue_email(send_welcome_email, user.id)
    return user


@router.post("/login", response_model=Token)
def login(
    request: Request,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbSession,
    cache: Cache,
):
    settings = get_settings()
    email = form_data.username.strip().lower()
    ip = request.client.host if request.client else "unknown"
    email_key = f"login:email:{email}"
    # Check limits BEFORE the slow password hash.
    for key, limit in (
        (f"login:ip:{ip}", settings.LOGIN_MAX_PER_IP),
        (email_key, settings.LOGIN_MAX_PER_EMAIL),
    ):
        retry_after = hit(cache, key, limit, settings.LOGIN_WINDOW_SECONDS)
        if retry_after is not None:
            raise HTTPException(
                status_code=429,
                detail="Too many login attempts, try again later",
                headers={"Retry-After": str(retry_after)},
            )

    user = db.scalars(select(User).where(User.email == email)).first()
    valid = verify_password(
        form_data.password, user.hashed_password if user else DUMMY_HASH
    )
    if user is None or not valid:
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    cache_delete(cache, email_key)
    return Token(access_token=create_access_token(user.id), token_type="bearer")

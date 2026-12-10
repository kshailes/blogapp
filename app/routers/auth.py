from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.errors import err
from app.models import User
from app.schema import Token, UserCreate, UserRead
from app.security import create_access_token, hash_password, verify_password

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
    return new_user


@router.post("/login", response_model=Token)
def login(form_data: Annotated[OAuth2PasswordRequestForm, Depends()], db: DbSession):
    email = form_data.username.lower()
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
    return Token(access_token=create_access_token(user.id), token_type="bearer")

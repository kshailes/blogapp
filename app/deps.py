# from typing import Annotated
#
# import jwt
# from fastapi import Depends, HTTPException
# from fastapi.security import OAuth2PasswordBearer
# from sqlalchemy.orm import Session
#
# from app.config import get_settings
# from app.database import get_db
# from app.models import User
#
# oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
#
#
# def get_current_user(
#     token: Annotated[str, Depends(oauth2_scheme)],
#     db: Annotated[Session, Depends(get_db)],
# ) -> User:
#     error = HTTPException(
#         status_code=401,
#         detail="Could not validate credentials.",
#         headers={"WWW-Authenticate": "Bearer"},
#     )
#     settings = get_settings()
#     try:
#         payload = jwt.decode(
#             token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
#         )
#         user_id = int(payload["sub"])
#     except (jwt.InvalidTokenError, KeyError, ValueError):
#         raise error
#     user = db.get(User, user_id)
#     if user is None:
#         raise error
#     return user

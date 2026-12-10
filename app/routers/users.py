from typing import Annotated

from fastapi import APIRouter, Depends

from app.deps import get_current_user
from app.errors import AUTH_ERRORS
from app.models import User
from app.schema import UserRead

router = APIRouter(prefix="/users", tags=["users"], responses={**AUTH_ERRORS})
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get("/me", response_model=UserRead)
def read_me(current_user: CurrentUser):
    return current_user

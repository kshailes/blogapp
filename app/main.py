import logging
import uuid
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from app.database import get_db
from app.errors import (
    VALIDATION_ERRORS,
    handle_exception,
    handle_http_exception,
    handle_request_validation_error,
)
from app.routers import auth, comments, posts, users

logger = logging.getLogger(__name__)

app = FastAPI(title="blog api", responses=VALIDATION_ERRORS)

app.add_exception_handler(StarletteHTTPException, handle_http_exception)
app.add_exception_handler(RequestValidationError, handle_request_validation_error)
app.add_exception_handler(Exception, handle_exception)


import re

from fastapi import Request

REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{1,64}$")


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", "")
    if not REQUEST_ID_PATTERN.match(request_id):
        request_id = uuid.uuid4().hex
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


app.include_router(users.router, prefix="/v1")
app.include_router(auth.router, prefix="/v1")
app.include_router(posts.router, prefix="/v1")
app.include_router(comments.router, prefix="/v1")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready(db: Annotated[Session, Depends(get_db)]):
    try:
        db.execute(text("SELECT 1"))
    except DBAPIError as exc:
        logger.warning("Readiness check failed: %s", exc.orig)
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    except SQLAlchemyError:
        logger.warning("Readiness check failed: database unreachable")
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return {"status": "ok"}

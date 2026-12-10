import uuid

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.errors import (
    VALIDATION_ERRORS,
    handle_exception,
    handle_http_exception,
    handle_request_validation_error,
)
from app.routers import auth, comments, posts, users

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

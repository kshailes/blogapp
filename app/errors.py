import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)
CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "validation_error",
    429: "too_many_requests",
    500: "internal_error",
}


def error_body(
    code: str, message: str, details=None, request_id: str | None = None
) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "request_id": request_id,
        }
    }


async def handle_http_exception(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(
            CODES.get(exc.status_code, "error"),
            str(exc.detail),
            request_id=getattr(request.state, "request_id", None),
        ),
        headers=exc.headers,
    )


async def handle_request_validation_error(
    request: Request, exc: RequestValidationError
):
    errors = exc.errors()
    details = []
    for error in errors:
        field = ".".join(str(part) for part in error["loc"])
        details.append({"field": field, "message": error["msg"]})
    return JSONResponse(
        status_code=422,
        content=error_body(
            "validation_error",
            "Request validation failed",
            details,
            request_id=getattr(request.state, "request_id", None),
        ),
    )


async def handle_exception(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    logger.exception("Unhandled error with request_id: %s", request_id)
    response = JSONResponse(
        status_code=500,
        content=error_body(
            "internal_error", "Internal Server Error", request_id=request_id
        ),
        headers={"X-Request-ID": request_id} if request_id else None,
    )

    return response


from pydantic import BaseModel


class FieldError(BaseModel):
    field: str
    message: str


class ErrorInfo(BaseModel):
    code: str
    message: str
    details: list[FieldError] | None = None
    request_id: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorInfo


def err(description: str) -> dict:
    return {"model": ErrorResponse, "description": description}


VALIDATION_ERRORS = {
    422: err("Request validation failed"),
    500: err("Internal server error"),
}
AUTH_ERRORS = {401: err("Missing or invalid token"), 403: err("Not allowed")}
NOT_FOUND = {404: err("Resource not found")}

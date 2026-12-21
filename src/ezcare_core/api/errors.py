"""Public API errors and request logging without request content."""

import logging
import time
from collections.abc import Awaitable, Callable
from enum import Enum
from uuid import uuid4

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)


class Failure(Enum):
    INVALID_CODE = (401, "The code is invalid or has expired. Request a new code if needed.")
    UNAUTHENTICATED = (401, "Sign in to continue.")
    DENIED = (403, "This session cannot access the requested workspace.")
    CONFLICT = (409, "Consent has changed. Review the current choice before trying again.")
    INVALID = (422, "Invalid request.")
    BODY_TOO_LARGE = (413, "The chat request is too large.")
    CHAT_CHANGED = (409, "The conversation changed. Reload it before sending another message.")
    CHAT_CANCELLED = (499, "The conversation request was cancelled.")
    CHAT_UNAVAILABLE = (503, "The chat assistant is temporarily unavailable. Try again.")
    RATE_LIMIT = (429, "Too many attempts. Wait before trying again.")
    UNAVAILABLE = (503, "The local service is unavailable. Try again later.")


class ServiceError(Exception):
    def __init__(self, failure: Failure) -> None:
        self.failure = failure


async def service_error(_request: Request, exception: ServiceError) -> JSONResponse:
    _request.state.failure_code = exception.failure.name
    status, detail = exception.failure.value
    return JSONResponse(
        {"code": exception.failure.name.lower(), "detail": detail}, status_code=status
    )


async def log_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = str(uuid4())
    started = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        response = JSONResponse({"detail": "Internal server error."}, status_code=500)

    response.headers["X-Request-ID"] = request_id
    response.headers["Cache-Control"] = "no-store"
    status_code = response.status_code
    level = logging.ERROR if status_code >= 500 else logging.INFO
    # Only the registered route template is logged, never the raw URL, query,
    # identifiers, request content or credentials.
    route = getattr(request.scope.get("route"), "path", "")
    route = route if route.startswith("/api/v1/") else "unmatched"
    logger.log(
        level,
        "request_completed request_id=%s status=%d route=%s elapsed_ms=%d failure=%s",
        request_id,
        status_code,
        route,
        round((time.monotonic() - started) * 1000),
        getattr(request.state, "failure_code", "none"),
    )
    return response


async def http_error(_request: Request, exception: HTTPException) -> JSONResponse:
    details = {
        404: "Resource not found.",
        405: "Method not allowed.",
    }
    status_code = exception.status_code
    fallback = "Internal server error." if status_code >= 500 else "Request could not be completed."
    headers = {
        name: value
        for name, value in (exception.headers or {}).items()
        if status_code == 405 and name.lower() == "allow"
    }
    return JSONResponse(
        {"detail": details.get(status_code, fallback)},
        status_code=status_code,
        headers=headers,
    )


async def validation_error(_request: Request, _exception: RequestValidationError) -> JSONResponse:
    return JSONResponse({"detail": "Invalid request."}, status_code=422)

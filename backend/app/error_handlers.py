"""Global FastAPI exception handlers."""

from __future__ import annotations

import sqlite3

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.constants import (
    AUTH_SCHEME_BEARER,
    ERR_CODE_BOUNDARY,
    ERR_CODE_CONFLICT,
    ERR_CODE_DEMO_CAPACITY,
    ERR_CODE_DEMO_EXPIRED,
    ERR_CODE_DEMO_LIMIT,
    ERR_CODE_FORBIDDEN,
    ERR_CODE_HTTP,
    ERR_CODE_INTERNAL,
    ERR_CODE_NOT_FOUND,
    ERR_CODE_RATE_LIMIT,
    ERR_CODE_UNAUTHORIZED,
    ERR_CODE_VALIDATION,
    ERR_INTERNAL_SERVER,
    ERR_VALIDATION_FAILED,
    HEADER_RETRY_AFTER,
    HEADER_WWW_AUTHENTICATE,
)
from app.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BoundaryError,
    DemoCapacityError,
    DemoLimitReachedError,
    DemoSessionGoneError,
    DuplicateBarcodeError,
    DuplicateFixtureError,
    DuplicateShelfError,
    DuplicateTemplateError,
    DuplicateUsernameError,
    ItemNotFoundError,
    OverlapError,
    RateLimitError,
    ShelfNotEmptyError,
    ValidationError,
)
from app.logger import get_logger
from app.schemas import ErrorDetail, ErrorResponse

_logger = get_logger(__name__)


def _error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[ErrorDetail] | None = None,
) -> JSONResponse:
    payload = ErrorResponse(code=code, message=message, details=details)
    return JSONResponse(status_code=status_code, content=payload.model_dump())


async def _handle_validation_error(_: Request, exc: ValidationError) -> JSONResponse:
    return _error_response(status.HTTP_422_UNPROCESSABLE_CONTENT, ERR_CODE_VALIDATION, str(exc))


async def _handle_boundary_error(_: Request, exc: BoundaryError) -> JSONResponse:
    return _error_response(status.HTTP_400_BAD_REQUEST, ERR_CODE_BOUNDARY, str(exc))


async def _handle_conflict_error(_: Request, exc: Exception) -> JSONResponse:
    return _error_response(status.HTTP_409_CONFLICT, ERR_CODE_CONFLICT, str(exc))


async def _handle_not_found_error(_: Request, exc: ItemNotFoundError) -> JSONResponse:
    return _error_response(status.HTTP_404_NOT_FOUND, ERR_CODE_NOT_FOUND, str(exc))


async def _handle_auth_error(_: Request, exc: AuthenticationError) -> JSONResponse:
    response = _error_response(status.HTTP_401_UNAUTHORIZED, ERR_CODE_UNAUTHORIZED, str(exc))
    response.headers[HEADER_WWW_AUTHENTICATE] = AUTH_SCHEME_BEARER
    return response


async def _handle_forbidden_error(request: Request, exc: AuthorizationError) -> JSONResponse:
    _logger.warning("Forbidden access on %s %s: %s", request.method, request.url.path, exc)
    return _error_response(status.HTTP_403_FORBIDDEN, ERR_CODE_FORBIDDEN, str(exc))


async def _handle_demo_gone_error(request: Request, exc: DemoSessionGoneError) -> JSONResponse:
    _logger.info("Expired demo session on %s %s", request.method, request.url.path)
    return _error_response(status.HTTP_410_GONE, ERR_CODE_DEMO_EXPIRED, str(exc))


async def _handle_demo_limit_error(request: Request, exc: DemoLimitReachedError) -> JSONResponse:
    _logger.info("Demo edit limit reached on %s %s", request.method, request.url.path)
    return _error_response(status.HTTP_429_TOO_MANY_REQUESTS, ERR_CODE_DEMO_LIMIT, str(exc))


async def _handle_demo_capacity_error(request: Request, exc: DemoCapacityError) -> JSONResponse:
    _logger.warning("Demo session capacity full on %s %s", request.method, request.url.path)
    return _error_response(status.HTTP_503_SERVICE_UNAVAILABLE, ERR_CODE_DEMO_CAPACITY, str(exc))


async def _handle_rate_limit_error(request: Request, exc: RateLimitError) -> JSONResponse:
    _logger.warning("Rate limit exceeded on %s %s", request.method, request.url.path)
    response = _error_response(status.HTTP_429_TOO_MANY_REQUESTS, ERR_CODE_RATE_LIMIT, str(exc))
    response.headers[HEADER_RETRY_AFTER] = str(exc.retry_after_seconds)
    return response


async def _handle_sqlite_error(request: Request, exc: sqlite3.Error) -> JSONResponse:
    _logger.exception("SQLite failure on %s %s: %s", request.method, request.url.path, exc)
    return _error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        ERR_CODE_INTERNAL,
        ERR_INTERNAL_SERVER,
    )


async def _handle_request_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        ErrorDetail(
            field=".".join(str(part) for part in err.get("loc", ())),
            message=str(err.get("msg", ERR_VALIDATION_FAILED)),
        )
        for err in exc.errors()
    ]
    return _error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        ERR_CODE_VALIDATION,
        ERR_VALIDATION_FAILED,
        details=details,
    )


async def _handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return _error_response(exc.status_code, ERR_CODE_HTTP, str(exc.detail))


async def _handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    _logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
    return _error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        ERR_CODE_INTERNAL,
        ERR_INTERNAL_SERVER,
    )


def register_error_handlers(app: FastAPI) -> None:
    """Attach standardized global error handlers."""
    app.add_exception_handler(ValidationError, _handle_validation_error)  # type: ignore[arg-type]
    app.add_exception_handler(BoundaryError, _handle_boundary_error)  # type: ignore[arg-type]
    for conflict_exc in (
        OverlapError,
        DuplicateShelfError,
        DuplicateBarcodeError,
        DuplicateUsernameError,
        DuplicateFixtureError,
        DuplicateTemplateError,
        ShelfNotEmptyError,
    ):
        app.add_exception_handler(conflict_exc, _handle_conflict_error)
    app.add_exception_handler(ItemNotFoundError, _handle_not_found_error)  # type: ignore[arg-type]
    app.add_exception_handler(AuthenticationError, _handle_auth_error)  # type: ignore[arg-type]
    app.add_exception_handler(AuthorizationError, _handle_forbidden_error)  # type: ignore[arg-type]
    app.add_exception_handler(DemoSessionGoneError, _handle_demo_gone_error)  # type: ignore[arg-type]
    app.add_exception_handler(DemoLimitReachedError, _handle_demo_limit_error)  # type: ignore[arg-type]
    app.add_exception_handler(DemoCapacityError, _handle_demo_capacity_error)  # type: ignore[arg-type]
    app.add_exception_handler(RateLimitError, _handle_rate_limit_error)  # type: ignore[arg-type]
    app.add_exception_handler(sqlite3.Error, _handle_sqlite_error)  # type: ignore[arg-type]
    app.add_exception_handler(
        RequestValidationError,
        _handle_request_validation,  # type: ignore[arg-type]
    )
    app.add_exception_handler(
        StarletteHTTPException,
        _handle_http_exception,  # type: ignore[arg-type]
    )
    app.add_exception_handler(Exception, _handle_unexpected_error)

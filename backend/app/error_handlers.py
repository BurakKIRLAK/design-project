"""Global FastAPI exception handlers."""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.constants import (
    ERR_CODE_BOUNDARY,
    ERR_CODE_CONFLICT,
    ERR_CODE_FORBIDDEN,
    ERR_CODE_HTTP,
    ERR_CODE_INTERNAL,
    ERR_CODE_NOT_FOUND,
    ERR_CODE_UNAUTHORIZED,
    ERR_CODE_VALIDATION,
    ERR_INTERNAL_SERVER,
    ERR_VALIDATION_FAILED,
)
from app.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BoundaryError,
    DuplicateBarcodeError,
    DuplicateShelfError,
    DuplicateUsernameError,
    ItemNotFoundError,
    OverlapError,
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
    response.headers["WWW-Authenticate"] = "Bearer"
    return response


async def _handle_forbidden_error(_: Request, exc: AuthorizationError) -> JSONResponse:
    return _error_response(status.HTTP_403_FORBIDDEN, ERR_CODE_FORBIDDEN, str(exc))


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
        ShelfNotEmptyError,
    ):
        app.add_exception_handler(conflict_exc, _handle_conflict_error)
    app.add_exception_handler(ItemNotFoundError, _handle_not_found_error)  # type: ignore[arg-type]
    app.add_exception_handler(AuthenticationError, _handle_auth_error)  # type: ignore[arg-type]
    app.add_exception_handler(AuthorizationError, _handle_forbidden_error)  # type: ignore[arg-type]
    app.add_exception_handler(
        RequestValidationError,
        _handle_request_validation,  # type: ignore[arg-type]
    )
    app.add_exception_handler(
        StarletteHTTPException,
        _handle_http_exception,  # type: ignore[arg-type]
    )
    app.add_exception_handler(Exception, _handle_unexpected_error)

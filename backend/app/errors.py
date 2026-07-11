from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiError(Exception):
    """Base for domain errors rendered as the shared error envelope.

    Subclasses set a stable ``code`` and HTTP ``status``. The envelope shape is
    ``{"error": {"code", "message"}}``.
    """

    code: str = "VALIDATION_ERROR"
    status: int = 422

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ValidationError(ApiError):
    code = "VALIDATION_ERROR"
    status = 422


class UnsupportedSymbol(ApiError):
    code = "UNSUPPORTED_SYMBOL"
    status = 422


class PriceUnavailable(ApiError):
    code = "PRICE_UNAVAILABLE"
    status = 409


class InsufficientCash(ApiError):
    code = "INSUFFICIENT_CASH"
    status = 409


class InsufficientShares(ApiError):
    code = "INSUFFICIENT_SHARES"
    status = 409


class LlmUnavailable(ApiError):
    code = "LLM_UNAVAILABLE"
    status = 409


def _envelope(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message}}


async def _api_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return JSONResponse(status_code=exc.status, content=_envelope(exc.code, exc.message))


async def _validation_error_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    parts = [
        f"{'.'.join(str(item) for item in err['loc'])}: {err['msg']}"
        for err in exc.errors()
    ]
    message = "; ".join(parts) or "invalid request"
    return JSONResponse(status_code=422, content=_envelope("VALIDATION_ERROR", message))


def install_error_handlers(app: FastAPI) -> None:
    """Register the envelope handlers. Starlette matches subclasses via the MRO."""
    app.add_exception_handler(ApiError, _api_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)

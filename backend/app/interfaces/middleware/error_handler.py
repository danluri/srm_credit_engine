"""Global error handler — maps domain exceptions to HTTP responses.

The domain raises typed exceptions; this module decides what status code they
deserve. By centralizing the mapping here we keep controllers thin and make
the error catalog explicit (helpful for API clients and SDKs).
"""

from __future__ import annotations

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.domain.exceptions.domain_errors import (
    ConcurrencyConflictError,
    CurrencyMismatchError,
    DomainError,
    ExchangeRateNotFoundError,
    InvalidMoneyError,
    InvalidReceivableError,
    PricingError,
    StaleExchangeRateError,
    TransactionStateError,
    UnknownCurrencyError,
    UnknownReceivableTypeError,
)

logger = structlog.get_logger()


_DOMAIN_STATUS_MAP: dict[type[DomainError], int] = {
    InvalidMoneyError: 400,
    InvalidReceivableError: 400,
    CurrencyMismatchError: 400,
    UnknownCurrencyError: 400,
    UnknownReceivableTypeError: 404,
    ExchangeRateNotFoundError: 404,
    StaleExchangeRateError: 409,
    TransactionStateError: 409,
    ConcurrencyConflictError: 409,
    PricingError: 422,
}


def _payload(
    code: str, message: str, details: dict[str, object] | None = None
) -> dict[str, object]:
    body: dict[str, object] = {"code": code, "message": message}
    if details:
        body["details"] = details
    return body


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
        status = _DOMAIN_STATUS_MAP.get(type(exc), 400)
        logger.warning("domain_error", code=exc.code, message=str(exc), status=status)
        return JSONResponse(status_code=status, content=_payload(exc.code, str(exc)))

    @app.exception_handler(RequestValidationError)
    async def validation_handler(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Pydantic v2 may include raw exception objects inside ``ctx``; drop
        # them so the response is safe to JSON-encode.
        errors = []
        for err in exc.errors():
            safe = {k: v for k, v in err.items() if k != "ctx"}
            ctx = err.get("ctx")
            if isinstance(ctx, dict):
                safe["ctx"] = {k: str(v) for k, v in ctx.items()}
            errors.append(safe)
        return JSONResponse(
            status_code=422,
            content=_payload(
                "validation_error",
                "Request body failed validation",
                details={"errors": errors},
            ),
        )

    @app.exception_handler(HTTPException)
    async def http_handler(_: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_payload(
                f"http_{exc.status_code}",
                str(exc.detail),
            ),
        )

    @app.exception_handler(Exception)
    async def unexpected_handler(req: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_exception", path=req.url.path)
        return JSONResponse(
            status_code=500,
            content=_payload(
                "internal_error",
                "Unexpected internal error. The incident has been logged.",
            ),
        )

"""Global exception handlers providing consistent JSON error responses."""

import logging
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("mario_analytics")


def format_error_response(
    status_code: int,
    code: str,
    message: str,
    details: Optional[List[Dict[str, Any]]] = None,
    headers: Optional[Dict[str, str]] = None,
) -> JSONResponse:
    """Build a uniform JSON error payload preserving top-level 'detail' compatibility."""
    error_body: Dict[str, Any] = {
        "code": code,
        "message": message,
        "status_code": status_code,
    }
    if details is not None:
        error_body["details"] = details

    return JSONResponse(
        status_code=status_code,
        content={
            "detail": message,
            "error": error_body,
        },
        headers=headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global HTTP, validation, and fallback 500 exception handlers."""

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code_map = {
            400: "BAD_REQUEST",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            429: "RATE_LIMIT_EXCEEDED",
        }
        code = code_map.get(exc.status_code, f"HTTP_{exc.status_code}")
        message = str(exc.detail) if exc.detail else "Request failed"
        return format_error_response(
            status_code=exc.status_code,
            code=code,
            message=message,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        cleaned_errors: List[Dict[str, Any]] = []
        messages: List[str] = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
            msg = err.get("msg", "Invalid value")
            cleaned_errors.append({
                "field": loc or "request",
                "message": msg,
                "type": err.get("type", "value_error"),
            })
            messages.append(f"{loc}: {msg}" if loc else msg)

        summary = "; ".join(messages) if messages else "Request validation failed"
        return format_error_response(
            status_code=422,
            code="VALIDATION_ERROR",
            message=summary,
            details=cleaned_errors,
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception during %s %s: %s", request.method, request.url.path, exc)
        return format_error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_ERROR",
            message="An unexpected internal error occurred.",
        )

"""Errors for the versioned API; legacy endpoints retain their original shape."""

from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse


class APIError(Exception):
    def __init__(
        self, status: int, code: str, message: str, details: Any = None, headers: dict[str, str] | None = None
    ) -> None:
        self.status = status
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers
        super().__init__(message)


async def handle_api_error(request: Request, exc: APIError) -> JSONResponse:
    payload: dict[str, Any] = {
        "code": exc.code,
        "message": exc.message,
        "request_id": getattr(request.state, "request_id", "unknown"),
    }
    if exc.details is not None:
        payload["details"] = exc.details
    return JSONResponse(status_code=exc.status, content={"error": payload}, headers=exc.headers)

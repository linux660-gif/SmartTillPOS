"""Gateway error type and the JSON error envelope used by every response (README: `{"error": {...}}`)."""

from __future__ import annotations

from typing import Any


class GatewayError(Exception):
    """An error the gateway answers itself, or that a request handler turns into a response."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers


def error_body(code: str, message: str, request_id: str | None, details: Any = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "request_id": request_id, "details": details}}

"""Domain errors that map to stable HTTP codes."""

from __future__ import annotations

from typing import Any, Optional


class DomainError(Exception):
    status_code = 500
    code = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: Optional[dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class DraftNotFound(DomainError):
    status_code = 404
    code = "DRAFT_NOT_FOUND"


class DraftNotEffective(DomainError):
    status_code = 409
    code = "DRAFT_NOT_EFFECTIVE"


class ClosedDoorNoRecap(DomainError):
    status_code = 409
    code = "CLOSED_DOOR_NO_RECAP"


class GatewayUnavailable(DomainError):
    status_code = 502
    code = "GATEWAY_UNAVAILABLE"


class GatewayOutputInvalid(DomainError):
    status_code = 502
    code = "GATEWAY_OUTPUT_INVALID"


class RecapOutputLeak(DomainError):
    status_code = 502
    code = "RECAP_OUTPUT_LEAK"

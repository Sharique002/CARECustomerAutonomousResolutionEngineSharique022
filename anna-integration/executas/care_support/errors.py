"""Structured error definitions for the CARE Anna Executa."""

from __future__ import annotations

from typing import Optional


# Standard JSON-RPC 2.0 error codes
JSONRPC_PARSE_ERROR = -32700
JSONRPC_INVALID_REQUEST = -32600
JSONRPC_METHOD_NOT_FOUND = -32601
JSONRPC_INVALID_PARAMS = -32602
JSONRPC_INTERNAL_ERROR = -32603

# Domain / tool-level error codes
ERR_VALIDATION = "VALIDATION_ERROR"
ERR_INVALID_IDENTITY = "INVALID_IDENTITY"
ERR_UNKNOWN_CUSTOMER = "UNKNOWN_CUSTOMER"
ERR_ORDER_NOT_FOUND = "ORDER_NOT_FOUND"
ERR_CARE_UNAVAILABLE = "CARE_UNAVAILABLE"
ERR_ACTION_FAILED = "ACTION_EXECUTION_FAILED"
ERR_INTERNAL = "INTERNAL_ERROR"


class CareExecutaError(Exception):
    """Base recoverable tool-level error mapped to InvokeResult(success=False)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status: str = "error",
        requires_escalation: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.requires_escalation = requires_escalation


class CareValidationError(CareExecutaError):
    """Raised when input arguments fail validation."""

    def __init__(self, message: str, *, code: str = ERR_VALIDATION) -> None:
        super().__init__(code, message, status="validation_error", requires_escalation=False)


class CareIdentityError(CareExecutaError):
    """Raised when customer identity is invalid, conflicting, or unknown."""

    def __init__(self, code: str, message: str, *, status: str = "identity_error") -> None:
        super().__init__(code, message, status=status, requires_escalation=False)


class CareOrderError(CareExecutaError):
    """Raised when an explicitly referenced order cannot be verified."""

    def __init__(self, message: str, *, code: str = ERR_ORDER_NOT_FOUND) -> None:
        super().__init__(code, message, status="order_not_found", requires_escalation=False)


class CareUnavailableError(CareExecutaError):
    """Raised when CARE core modules or data files cannot be loaded."""

    def __init__(self, message: str, *, code: str = ERR_CARE_UNAVAILABLE) -> None:
        super().__init__(code, message, status="unavailable", requires_escalation=True)


class JsonRpcProtocolError(Exception):
    """Raised for protocol-level JSON-RPC errors (maps to JSON-RPC error frame)."""

    def __init__(self, code: int, message: str, data: Optional[dict] = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data

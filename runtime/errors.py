"""Safe provider diagnostics: codes and metadata only, never raw response text."""

import re
from enum import Enum


class ErrorCode(str, Enum):
    AUTHENTICATION = "AUTHENTICATION"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    RATE_LIMITED = "RATE_LIMITED"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    TIMEOUT = "TIMEOUT"
    CONNECTION_ERROR = "CONNECTION_ERROR"
    INVALID_REQUEST = "INVALID_REQUEST"
    NOT_FOUND = "NOT_FOUND"
    REQUEST_TOO_LARGE = "REQUEST_TOO_LARGE"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    REDIRECT_REJECTED = "REDIRECT_REJECTED"
    UNKNOWN = "UNKNOWN"


class ProviderError(RuntimeError):
    def __init__(
        self,
        message: str = "",
        *,
        code: ErrorCode = ErrorCode.UNKNOWN,
        http_status: int | None = None,
        request_id: str | None = None,
    ):
        super().__init__("Provider request failed")
        self.code = code
        self.http_status = http_status
        self.request_id = (
            request_id
            if request_id and re.fullmatch(r"req_[A-Za-z0-9_-]{1,120}", request_id)
            else None
        )

    def public(self) -> dict:
        return {
            "code": self.code.value,
            "retryable": self.code
            in (
                ErrorCode.TIMEOUT,
                ErrorCode.CONNECTION_ERROR,
                ErrorCode.RATE_LIMITED,
                ErrorCode.PROVIDER_UNAVAILABLE,
            ),
            "http_status": self.http_status,
            "request_id": self.request_id,
        }


def http_code(status: int, error_type: object = None) -> ErrorCode:
    if error_type in ("insufficient_quota", "billing_hard_limit_reached", "credit_balance_too_low"):
        return ErrorCode.QUOTA_EXCEEDED
    if status == 401:
        return ErrorCode.AUTHENTICATION
    if status == 403:
        return ErrorCode.PERMISSION_DENIED
    if status == 404:
        return ErrorCode.NOT_FOUND
    if status == 408:
        return ErrorCode.TIMEOUT
    if status == 413:
        return ErrorCode.REQUEST_TOO_LARGE
    if status == 429:
        return ErrorCode.RATE_LIMITED
    if 300 <= status < 400:
        return ErrorCode.REDIRECT_REJECTED
    if status >= 500:
        return ErrorCode.PROVIDER_UNAVAILABLE
    return ErrorCode.INVALID_REQUEST

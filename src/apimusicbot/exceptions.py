"""Exception hierarchy and secret-redaction helpers for apimusicbot."""

from __future__ import annotations

import re
from collections.abc import Iterable


def redact_secrets(text: str, secrets: Iterable[str] = ()) -> str:
    """Redact API keys, bearer tokens, and query-string credentials from text."""
    if not text:
        return text
    cleaned = str(text)
    for secret in secrets:
        if secret and len(secret) >= 4:
            cleaned = cleaned.replace(secret, "***REDACTED***")
    # Redact api_key query params and /downloads/<api_key>/ path segments
    cleaned = re.sub(
        r"([?&]api_key=)[^&\s\"']+",
        r"\1***REDACTED***",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"(/downloads/)[^/\s\"']+(/)",
        r"\1***REDACTED***\2",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"(Authorization:\s*Bearer\s+)[^\s\"']+",
        r"\1***REDACTED***",
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned


class APIMusicBotError(Exception):
    """Base exception for all apimusicbot errors."""

    def __init__(self, message: str, *, platform: str | None = None) -> None:
        self.platform = platform
        super().__init__(redact_secrets(message))


class ValidationError(APIMusicBotError, ValueError):
    """Raised when caller input fails validation."""


class APIError(APIMusicBotError):
    """Raised when the remote API returns an unexpected or malformed response."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        endpoint: str | None = None,
        platform: str | None = None,
    ) -> None:
        self.status_code = status_code
        self.endpoint = endpoint
        super().__init__(message, platform=platform)


class AuthenticationError(APIError):
    """Raised when the API rejects credentials (HTTP 401/403) or required auth is missing."""


class RateLimitError(APIError):
    """Raised when the API enforces rate limits (HTTP 429)."""

    def __init__(
        self,
        message: str = "API rate limit exceeded.",
        *,
        retry_after: float | None = None,
        status_code: int | None = 429,
        endpoint: str | None = None,
        platform: str | None = None,
    ) -> None:
        self.retry_after = retry_after
        super().__init__(
            message,
            status_code=status_code,
            endpoint=endpoint,
            platform=platform,
        )


class NotFoundError(APIError):
    """Raised when a requested track, playlist, or media resource does not exist."""


class UnsupportedPlatformError(APIMusicBotError):
    """Raised when a URL or platform identifier is not supported."""


class UnsupportedOperationError(APIMusicBotError):
    """Raised when a platform does not support the requested operation."""


class StreamError(APIMusicBotError):
    """Raised when audio/video chunked streaming fails or is interrupted."""


class DownloadError(APIMusicBotError):
    """Raised when downloading media to disk fails or cannot be verified."""

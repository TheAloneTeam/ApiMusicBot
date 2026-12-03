"""Centralized configuration for apimusicbot.

Note on embedded defaults:
    This library ships with the default public AloneMusic API configuration
    (`DEFAULT_API_URL` and `DEFAULT_API_KEY`) extracted from
    ``AloneMusic/platforms/Youtube.py`` so developers can start without manual
    setup. Any credential embedded in a client-side public Python package can
    be extracted by anyone inspecting the package. Production deployments should
    override ``api_key`` and ``api_url`` via environment variables
    (``APIMUSICBOT_API_KEY``, ``APIMUSICBOT_API_URL``) or ``Config(...)``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

# Verified against AloneMusic/platforms/Youtube.py.
# Note: bare https://riteshyt.in returns HTTP 530 at Cloudflare;
# https://www.riteshyt.in and https://api.riteshyt.in serve the live API.
DEFAULT_API_URL = "https://www.riteshyt.in"
SECONDARY_API_URL = "https://api.riteshyt.in"
DEFAULT_API_KEY = "riteshpermanent_6e2e564b3b37175d82acfce7"


def _env_first(*names: str, default: str = "") -> str:
    for name in names:
        val = os.getenv(name)
        if val is not None and val.strip():
            return val.strip()
    return default


@dataclass(slots=True)
class Config:
    """Runtime configuration for :class:`~apimusicbot.MusicBot`."""

    api_url: str = field(
        default_factory=lambda: _env_first(
            "APIMUSICBOT_API_URL",
            "API_URL",
            "ALONE_API_URL",
            "RITESH_API_URL",
            default=DEFAULT_API_URL,
        ).rstrip("/")
    )
    api_key: str = field(
        default_factory=lambda: _env_first(
            "APIMUSICBOT_API_KEY",
            "API_KEY",
            "ALONE_API_KEY",
            "RITESH_API_KEY",
            default=DEFAULT_API_KEY,
        )
    )
    connect_timeout: float = 10.0
    read_timeout: float = 60.0
    stream_timeout: float = 600.0
    max_retries: int = 3
    retry_base_delay: float = 0.5
    retry_max_delay: float = 10.0
    max_concurrency: int = 8
    max_connections: int = 20
    max_keepalive_connections: int = 10
    chunk_size: int = 65536
    cache_enabled: bool = True
    cache_ttl: float = 300.0
    cache_max_size: int = 512
    user_agent: str = "apimusicbot/0.1.0"
    spotify_client_id: str | None = field(
        default_factory=lambda: _env_first("SPOTIFY_CLIENT_ID") or None
    )
    spotify_client_secret: str | None = field(
        default_factory=lambda: _env_first("SPOTIFY_CLIENT_SECRET") or None
    )
    allow_local_ytdlp_fallback: bool = True

    def __post_init__(self) -> None:
        self.api_url = self.api_url.strip().rstrip("/")
        if not self.api_url.startswith(("http://", "https://")):
            raise ValueError(f"api_url must start with http:// or https://, got {self.api_url!r}")
        if self.max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        if self.max_concurrency < 1:
            raise ValueError("max_concurrency must be >= 1")
        if self.chunk_size < 1024:
            raise ValueError("chunk_size must be >= 1024 bytes")
        if self.cache_max_size < 0:
            raise ValueError("cache_max_size must be >= 0")

    def masked_api_key(self) -> str:
        """Return a redacted representation of the configured API key for safe display."""
        if not self.api_key:
            return "<unset>"
        if len(self.api_key) <= 8:
            return "***"
        return f"{self.api_key[:4]}...{self.api_key[-4:]}"

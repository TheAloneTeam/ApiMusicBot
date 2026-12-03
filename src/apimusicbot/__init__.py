"""APIMusicBot — Standalone async multi-platform music client library."""

from __future__ import annotations

from .cache import TTLCache
from .client import MusicBot
from .config import DEFAULT_API_KEY, DEFAULT_API_URL, SECONDARY_API_URL, Config
from .exceptions import (
    APIError,
    APIMusicBotError,
    AuthenticationError,
    DownloadError,
    NotFoundError,
    RateLimitError,
    StreamError,
    UnsupportedOperationError,
    UnsupportedPlatformError,
    ValidationError,
    redact_secrets,
)
from .models import (
    DownloadResult,
    LyricsResult,
    MediaFormat,
    PlatformCapabilities,
    Playlist,
    SearchResult,
    Track,
)
from .platforms import (
    AppleMusicClient as AppleMusic,
)
from .platforms import (
    InstagramClient as Instagram,
)
from .platforms import (
    SoundCloudClient as SoundCloud,
)
from .platforms import (
    SpotifyClient as Spotify,
)
from .platforms import (
    TelegramClient as Telegram,
)
from .platforms import (
    YouTubeClient as YouTube,
)
from .registry import PlatformRegistry
from .streaming import AudioStream

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "APIError",
    "APIMusicBotError",
    "AppleMusic",
    "AudioStream",
    "AuthenticationError",
    "Config",
    "DEFAULT_API_KEY",
    "DEFAULT_API_URL",
    "DownloadError",
    "DownloadResult",
    "Instagram",
    "LyricsResult",
    "MediaFormat",
    "MusicBot",
    "NotFoundError",
    "PlatformCapabilities",
    "PlatformRegistry",
    "Playlist",
    "RateLimitError",
    "SECONDARY_API_URL",
    "SearchResult",
    "SoundCloud",
    "Spotify",
    "StreamError",
    "TTLCache",
    "Telegram",
    "Track",
    "UnsupportedOperationError",
    "UnsupportedPlatformError",
    "ValidationError",
    "YouTube",
    "redact_secrets",
]

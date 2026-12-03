"""Platform registry and URL/identifier detection for apimusicbot."""

from __future__ import annotations

import re
from typing import Any

from .cache import TTLCache
from .config import Config
from .exceptions import UnsupportedPlatformError, ValidationError
from .models import PlatformCapabilities
from .platforms import (
    EXTRA_PLATFORM_PATTERNS,
    APIDelegatedMediaPlatform,
    AppleMusicClient,
    BasePlatform,
    InstagramClient,
    SoundCloudClient,
    SpotifyClient,
    TelegramClient,
    YouTubeClient,
)
from .transport import AsyncTransport

_PLATFORM_ALIASES: dict[str, str] = {
    "yt": "youtube",
    "youtube": "youtube",
    "sp": "spotify",
    "spotify": "spotify",
    "apple": "applemusic",
    "apple_music": "applemusic",
    "applemusic": "applemusic",
    "ig": "instagram",
    "insta": "instagram",
    "instagram": "instagram",
    "tg": "telegram",
    "telegram": "telegram",
    "sc": "soundcloud",
    "soundcloud": "soundcloud",
    "saavn": "jiosaavn",
    "jiosaavn": "jiosaavn",
    "x": "twitter",
}

_URL_SCHEME_RE = re.compile(r"^https?://", re.IGNORECASE)


def normalize_platform_name(name: str) -> str:
    key = name.strip().lower().replace("-", "_")
    return _PLATFORM_ALIASES.get(key, key)


class PlatformRegistry:
    """Registry holding platform adapters and resolving URLs/identifiers."""

    def __init__(
        self,
        transport: AsyncTransport,
        config: Config,
        cache: TTLCache[Any] | None = None,
        *,
        telegram_client: Any = None,
    ) -> None:
        self._adapters: dict[str, BasePlatform] = {}
        self.register(YouTubeClient(transport, config, cache))
        self.register(SpotifyClient(transport, config, cache))
        self.register(AppleMusicClient(transport, config, cache))
        self.register(InstagramClient(transport, config, cache))
        self.register(TelegramClient(transport, config, cache, telegram_client=telegram_client))
        self.register(SoundCloudClient(transport, config, cache))

        for name, patterns in EXTRA_PLATFORM_PATTERNS.items():
            self.register(
                APIDelegatedMediaPlatform(
                    transport,
                    config,
                    cache,
                    platform_name=name,
                    patterns=patterns,
                )
            )

    def register(self, adapter: BasePlatform) -> None:
        self._adapters[adapter.name] = adapter

    def get(self, platform: str) -> BasePlatform:
        if not isinstance(platform, str) or not platform.strip():
            raise ValidationError("platform must be a non-empty string.")
        canonical = normalize_platform_name(platform)
        adapter = self._adapters.get(canonical)
        if adapter is None:
            raise UnsupportedPlatformError(
                f"Unsupported platform '{platform}'. Supported: {', '.join(self.list_platforms())}",
                platform=platform,
            )
        return adapter

    def list_platforms(self) -> list[str]:
        return sorted(self._adapters.keys())

    def capabilities(self) -> dict[str, PlatformCapabilities]:
        return {name: adapter.capabilities for name, adapter in sorted(self._adapters.items())}

    def detect_name(self, identifier_or_url: str, *, allow_text_fallback: bool = True) -> str:
        if not isinstance(identifier_or_url, str) or not identifier_or_url.strip():
            raise ValidationError("identifier_or_url must be a non-empty string.")
        text = identifier_or_url.strip()

        # Check primary platforms in deterministic priority order first
        ordered = ["youtube", "spotify", "applemusic", "instagram", "telegram", "soundcloud"]
        for key in ordered:
            adapter = self._adapters.get(key)
            if adapter and adapter.matches(text):
                return adapter.name

        for name, adapter in self._adapters.items():
            if name in ordered:
                continue
            if adapter.matches(text):
                return adapter.name

        if _URL_SCHEME_RE.match(text):
            raise UnsupportedPlatformError(
                f"No supported platform adapter matched URL: {text}",
            )

        if allow_text_fallback:
            return "youtube"
        raise UnsupportedPlatformError(f"Could not detect platform for input: {text}")

    def resolve_adapter(
        self,
        identifier_or_url: str,
        *,
        platform: str | None = None,
        allow_text_fallback: bool = True,
    ) -> BasePlatform:
        if platform is not None:
            return self.get(platform)
        detected = self.detect_name(identifier_or_url, allow_text_fallback=allow_text_fallback)
        return self._adapters[detected]

"""Primary high-level async client interface for apimusicbot."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from .cache import TTLCache
from .config import Config
from .exceptions import UnsupportedOperationError, ValidationError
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
    AppleMusicClient,
    InstagramClient,
    SoundCloudClient,
    SpotifyClient,
    TelegramClient,
    YouTubeClient,
)
from .registry import PlatformRegistry
from .streaming import AudioStream, ProgressCallback
from .transport import AsyncTransport


class MusicBot:
    """Unified asynchronous multi-platform music client.

    Example:
        ```python
        import asyncio
        from apimusicbot import MusicBot

        async def main():
            async with MusicBot() as music:
                results = await music.search("Arijit Singh")
                for song in results:
                    print(song)

        asyncio.run(main())
        ```
    """

    def __init__(
        self,
        config: Config | None = None,
        *,
        api_url: str | None = None,
        api_key: str | None = None,
        http_client: httpx.AsyncClient | None = None,
        telegram_client: Any = None,
    ) -> None:
        if config is None:
            cfg_kwargs: dict[str, Any] = {}
            if api_url is not None:
                cfg_kwargs["api_url"] = api_url
            if api_key is not None:
                cfg_kwargs["api_key"] = api_key
            config = Config(**cfg_kwargs)

        self.config = config
        self.transport = AsyncTransport(config, http_client=http_client)
        self.cache: TTLCache[Any] | None = (
            TTLCache(max_size=config.cache_max_size, ttl_seconds=config.cache_ttl)
            if config.cache_enabled
            else None
        )
        self.registry = PlatformRegistry(
            self.transport,
            self.config,
            self.cache,
            telegram_client=telegram_client,
        )

    async def __aenter__(self) -> MusicBot:
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.close()

    async def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        await self.transport.aclose()

    @property
    def youtube(self) -> YouTubeClient:
        adapter = self.registry.get("youtube")
        assert isinstance(adapter, YouTubeClient)
        return adapter

    @property
    def spotify(self) -> SpotifyClient:
        adapter = self.registry.get("spotify")
        assert isinstance(adapter, SpotifyClient)
        return adapter

    @property
    def apple_music(self) -> AppleMusicClient:
        adapter = self.registry.get("applemusic")
        assert isinstance(adapter, AppleMusicClient)
        return adapter

    @property
    def instagram(self) -> InstagramClient:
        adapter = self.registry.get("instagram")
        assert isinstance(adapter, InstagramClient)
        return adapter

    @property
    def telegram(self) -> TelegramClient:
        adapter = self.registry.get("telegram")
        assert isinstance(adapter, TelegramClient)
        return adapter

    @property
    def soundcloud(self) -> SoundCloudClient:
        adapter = self.registry.get("soundcloud")
        assert isinstance(adapter, SoundCloudClient)
        return adapter

    def supported_platforms(self) -> list[str]:
        """Return all registered platform identifiers."""
        return self.registry.list_platforms()

    def detect_platform(self, identifier_or_url: str) -> str:
        """Detect the platform for a URL or identifier."""
        return self.registry.detect_name(identifier_or_url, allow_text_fallback=True)

    def get_capabilities(
        self, platform: str | None = None
    ) -> PlatformCapabilities | dict[str, PlatformCapabilities]:
        """Return explicit capability metadata for a platform or all platforms."""
        if platform is not None:
            return self.registry.get(platform).capabilities
        return self.registry.capabilities()

    async def clear_cache(self) -> None:
        """Clear the in-memory metadata cache."""
        if self.cache is not None:
            await self.cache.clear()

    async def search(
        self,
        query: str,
        *,
        platform: str = "youtube",
        limit: int = 10,
        **options: Any,
    ) -> list[SearchResult]:
        adapter = self.registry.get(platform)
        return await adapter.search(query, limit=limit, **options)

    async def get_details(
        self,
        identifier: str,
        *,
        platform: str | None = None,
        **options: Any,
    ) -> Track:
        adapter = self.registry.resolve_adapter(identifier, platform=platform)
        return await adapter.get_details(identifier, **options)

    async def get_playlist(
        self,
        identifier: str,
        *,
        platform: str | None = None,
        limit: int = 25,
        **options: Any,
    ) -> Playlist:
        adapter = self.registry.resolve_adapter(identifier, platform=platform)
        return await adapter.get_playlist(identifier, limit=limit, **options)

    async def get_formats(
        self,
        identifier: str,
        *,
        platform: str | None = None,
        **options: Any,
    ) -> list[MediaFormat]:
        adapter = self.registry.resolve_adapter(identifier, platform=platform)
        return await adapter.get_formats(identifier, **options)

    async def get_stream(
        self,
        identifier: str,
        *,
        platform: str | None = None,
        media_type: str = "audio",
        range_start: int | None = None,
        range_end: int | None = None,
        chunk_size: int | None = None,
        **options: Any,
    ) -> AudioStream:
        adapter = self.registry.resolve_adapter(identifier, platform=platform)
        return await adapter.get_stream(
            identifier,
            media_type=media_type,
            range_start=range_start,
            range_end=range_end,
            chunk_size=chunk_size,
            **options,
        )

    async def download(
        self,
        identifier: str,
        destination: str | Path | None = None,
        *,
        platform: str | None = None,
        media_type: str = "audio",
        overwrite: bool = False,
        resume: bool = False,
        progress: ProgressCallback | None = None,
        **options: Any,
    ) -> DownloadResult:
        adapter = self.registry.resolve_adapter(identifier, platform=platform)
        return await adapter.download(
            identifier,
            destination=destination,
            media_type=media_type,
            overwrite=overwrite,
            resume=resume,
            progress=progress,
            **options,
        )

    async def resolve_url(
        self,
        url: str,
        *,
        platform: str | None = None,
        **options: Any,
    ) -> Track:
        if not isinstance(url, str) or not url.strip():
            raise ValidationError("url must be a non-empty string.")
        adapter = self.registry.resolve_adapter(
            url,
            platform=platform,
            allow_text_fallback=False,
        )
        return await adapter.resolve_url(url, **options)

    async def prefetch_bulk(
        self,
        identifiers: list[str],
        *,
        platform: str = "youtube",
        media_type: str = "audio",
        **options: Any,
    ) -> dict[str, Any]:
        adapter = self.registry.get(platform)
        if not adapter.capabilities.prefetch:
            raise UnsupportedOperationError(
                f"Platform '{adapter.name}' does not support bulk prefetching.",
                platform=adapter.name,
            )
        return await adapter.prefetch_bulk(identifiers, media_type=media_type, **options)

    async def get_mix(self, query_or_id: str, *, limit: int = 15) -> list[SearchResult]:
        return await self.youtube.get_mix(query_or_id, limit=limit)

    async def get_lyrics(self, query: str) -> LyricsResult:
        return await self.youtube.get_lyrics(query)

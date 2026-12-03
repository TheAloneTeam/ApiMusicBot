"""Base platform interface and shared response parsing helpers."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import httpx

from ..cache import TTLCache
from ..config import Config
from ..exceptions import UnsupportedOperationError, ValidationError
from ..models import (
    DownloadResult,
    MediaFormat,
    PlatformCapabilities,
    Playlist,
    SearchResult,
    Track,
    format_duration,
    parse_duration_seconds,
)
from ..streaming import AudioStream, ProgressCallback
from ..transport import AsyncTransport


def require_non_empty(value: str, field_name: str = "identifier") -> str:
    """Validate that a string input is non-empty after stripping whitespace."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty string.")
    return value.strip()


def parse_api_get_track(data: dict[str, Any], *, fallback_url: str | None = None) -> Track:
    """Normalize a JSON payload from ``/api/get`` into a :class:`Track`."""
    platform = str(data.get("platform") or "generic").lower()
    raw_id = str(data.get("id") or data.get("vidid") or fallback_url or "")
    title = str(data.get("title") or raw_id or "Unknown Track")

    author_obj = data.get("author")
    artist: str | None = None
    if isinstance(author_obj, dict):
        artist = author_obj.get("name") or author_obj.get("username")
    elif isinstance(author_obj, str):
        artist = author_obj
    if not artist:
        artist = data.get("uploader") or data.get("artist")

    raw_extra = data.get("extra")
    extra: dict[str, Any] = raw_extra if isinstance(raw_extra, dict) else {}
    album = data.get("album") or extra.get("album")

    duration_sec = parse_duration_seconds(data.get("duration"))
    duration_text = data.get("duration_string") or format_duration(duration_sec)

    formats: list[MediaFormat] = []
    preview_url: str | None = extra.get("preview_url")
    raw_formats = data.get("formats")
    if isinstance(raw_formats, list):
        for item in raw_formats:
            if not isinstance(item, dict):
                continue
            fmt = MediaFormat(
                format_id=str(item.get("format_id") or item.get("ext") or "unknown"),
                ext=item.get("ext"),
                quality=str(item.get("quality")) if item.get("quality") is not None else None,
                media_type=str(item.get("type") or "audio"),
                url=item.get("url"),
                direct_url=item.get("direct_url"),
                bitrate=item.get("bitrate"),
                filesize=item.get("filesize"),
                width=item.get("width"),
                height=item.get("height"),
                has_audio=item.get("has_audio"),
                note=item.get("format_note"),
            )
            formats.append(fmt)
            if not preview_url and "preview" in fmt.format_id.lower():
                preview_url = fmt.direct_url or fmt.url

    download_url = data.get("download_url")
    is_direct = bool(download_url) or (platform == "youtube" and bool(raw_id))
    if platform in ("spotify", "applemusic"):
        # Spotify /api/get only exposes 30s previews; Apple Music exposes no direct audio.
        is_direct = False

    return Track(
        id=raw_id,
        title=title,
        platform=platform,
        url=data.get("url") or fallback_url,
        artist=artist,
        album=album,
        duration_seconds=duration_sec,
        duration_text=duration_text,
        thumbnail=data.get("thumbnail") or data.get("thumb"),
        media_type=str(data.get("media_type") or "audio"),
        stream_url=download_url,
        preview_url=preview_url,
        formats=formats,
        cached_on_server=data.get("cached"),
        is_direct_streamable=is_direct,
        extra=dict(extra),
    )


class BasePlatform:
    """Base class for all platform adapters."""

    name: str = "base"
    url_patterns: tuple[re.Pattern[str], ...] = ()
    capabilities: PlatformCapabilities = PlatformCapabilities(platform="base")

    def __init__(
        self,
        transport: AsyncTransport | None = None,
        config: Config | None = None,
        cache: TTLCache[Any] | None = None,
        *,
        api_url: str | None = None,
        api_key: str | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if config is None:
            cfg_kwargs: dict[str, Any] = {}
            if api_url is not None:
                cfg_kwargs["api_url"] = api_url
            if api_key is not None:
                cfg_kwargs["api_key"] = api_key
            config = Config(**cfg_kwargs)
        self.config = config
        self._owns_transport = transport is None
        self.transport = transport or AsyncTransport(config, http_client=http_client)
        self.cache = (
            cache
            if cache is not None
            else (
                TTLCache(max_size=config.cache_max_size, ttl_seconds=config.cache_ttl)
                if config.cache_enabled
                else None
            )
        )

    async def __aenter__(self) -> BasePlatform:
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.close()

    async def close(self) -> None:
        if self._owns_transport:
            await self.transport.aclose()

    def matches(self, identifier_or_url: str) -> bool:
        text = str(identifier_or_url).strip()
        return any(p.search(text) for p in self.url_patterns)

    def _unsupported(self, operation: str, reason: str | None = None) -> UnsupportedOperationError:
        msg = f"Platform '{self.name}' does not support '{operation}'."
        if reason:
            msg = f"{msg} {reason}"
        elif self.capabilities.notes:
            msg = f"{msg} {self.capabilities.notes}"
        return UnsupportedOperationError(msg, platform=self.name)

    async def search(self, query: str, *, limit: int = 10, **options: Any) -> list[SearchResult]:
        raise self._unsupported("search")

    async def get_details(self, identifier: str, **options: Any) -> Track:
        raise self._unsupported("get_details")

    async def get_playlist(self, identifier: str, *, limit: int = 25, **options: Any) -> Playlist:
        raise self._unsupported("get_playlist")

    async def get_formats(self, identifier: str, **options: Any) -> list[MediaFormat]:
        raise self._unsupported("get_formats")

    async def get_stream(self, identifier: str, **options: Any) -> AudioStream:
        raise self._unsupported("get_stream")

    async def download(
        self,
        identifier: str,
        destination: str | Path | None = None,
        *,
        progress: ProgressCallback | None = None,
        **options: Any,
    ) -> DownloadResult:
        raise self._unsupported("download")

    async def resolve_url(self, url: str, **options: Any) -> Track:
        return await self.get_details(url, **options)

    async def prefetch(self, identifier: str, **options: Any) -> bool:
        raise self._unsupported("prefetch")

    async def prefetch_bulk(self, identifiers: list[str], **options: Any) -> dict[str, Any]:
        raise self._unsupported("prefetch_bulk")

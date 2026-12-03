"""API-delegated platform adapters covering AllSupport platforms from AloneMusic."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..exceptions import ValidationError
from ..models import DownloadResult, MediaFormat, PlatformCapabilities, Track
from ..streaming import AudioStream, ProgressCallback, stream_to_file
from .base import BasePlatform, parse_api_get_track, require_non_empty

# All additional platforms declared in AloneMusic/platforms/AllSupport.py
EXTRA_PLATFORM_PATTERNS: dict[str, tuple[str, ...]] = {
    "jiosaavn": (r"(?:jiosaavn|saavn)\.com",),
    "deezer": (r"deezer\.com",),
    "gaana": (r"gaana\.com",),
    "resso": (r"(?:m\.)?resso\.(?:com|link)",),
    "tiktok": (r"(?:tiktok\.com|douyin\.com)",),
    "twitter": (r"(?:twitter\.com|(?:^|[/.])x\.com)",),
    "facebook": (r"(?:facebook\.com|fb\.watch)",),
    "bilibili": (r"(?:bilibili\.com|b23\.tv)",),
    "pinterest": (r"(?:pinterest\.com|pin\.it)",),
    "terabox": (r"(?:terabox|1024tera)",),
    "dailymotion": (r"(?:dailymotion\.com|dai\.ly)",),
    "tidal": (r"tidal\.com",),
    "reddit": (r"reddit\.com",),
    "snapchat": (r"(?:snapchat\.com|story\.snapchat\.com)",),
    "twitch": (r"twitch\.tv",),
    "kick": (r"kick\.com",),
    "threads": (r"threads\.net",),
    "tumblr": (r"tumblr\.com",),
    "vimeo": (r"vimeo\.com",),
    "audiomack": (r"audiomack\.com",),
    "bandcamp": (r"bandcamp\.com",),
    "boomplay": (r"boomplay\.com",),
    "mixcloud": (r"mixcloud\.com",),
    "anghami": (r"anghami\.com",),
    "vk": (r"vk\.com",),
    "rumble": (r"rumble\.com",),
    "streamable": (r"streamable\.com",),
    "okru": (r"ok\.ru",),
    "coub": (r"coub\.com",),
}


class APIDelegatedMediaPlatform(BasePlatform):
    """Shared base for platforms delegated to AloneMusic API ``/api/get`` and ``/download``."""

    def __init__(
        self,
        transport=None,
        config=None,
        cache=None,
        *,
        platform_name: str | None = None,
        patterns: tuple[str, ...] = (),
        notes: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(transport, config, cache, **kwargs)
        if platform_name:
            self.name = platform_name
        if patterns:
            self.url_patterns = tuple(re.compile(p, re.IGNORECASE) for p in patterns)
        if platform_name or notes:
            self.capabilities = PlatformCapabilities(
                platform=self.name,
                search=False,
                details=True,
                playlist=False,
                formats=True,
                stream=True,
                download=True,
                resolve_url=True,
                prefetch=False,
                requires_auth=False,
                direct_media_available=True,
                notes=notes
                or (
                    f"Delegates {self.name} extraction and delivery to the AloneMusic API "
                    "(/api/get and /download). Availability depends on server-side extractor "
                    "support and valid public links."
                ),
            )

    async def get_details(self, identifier: str, **options: Any) -> Track:
        url = require_non_empty(identifier, "identifier")
        cache_key = f"{self.name}:details:{url}"
        if self.cache is not None:
            cached = await self.cache.get(cache_key)
            if isinstance(cached, Track):
                return cached
        data = await self.transport.get_json(
            "/api/get",
            params=self.transport.build_params({"url": url}),
        )
        track = parse_api_get_track(data, fallback_url=url)
        if self.cache is not None:
            await self.cache.set(cache_key, track)
        return track

    async def get_formats(self, identifier: str, **options: Any) -> list[MediaFormat]:
        track = await self.get_details(identifier, **options)
        return list(track.formats)

    def _resolve_stream_request(
        self,
        url: str,
        *,
        media_type: str = "audio",
    ) -> tuple[str, dict[str, Any] | None]:
        if media_type not in ("audio", "video"):
            raise ValidationError("media_type must be 'audio' or 'video'.")
        return "/download", self.transport.build_params({"query": url, "dl_type": media_type})

    async def get_stream(
        self,
        identifier: str,
        *,
        media_type: str = "audio",
        range_start: int | None = None,
        range_end: int | None = None,
        chunk_size: int | None = None,
        **options: Any,
    ) -> AudioStream:
        url = require_non_empty(identifier, "identifier")
        # Verify extractor resolves metadata or direct stream before opening stream
        track = await self.get_details(url)
        target_url = track.stream_url or "/download"
        params = (
            None
            if track.stream_url
            else self.transport.build_params({"query": url, "dl_type": media_type})
        )
        if (
            target_url.startswith("/api/stream")
            and self.config.api_key
            and "api_key=" not in target_url
        ):
            params = self.transport.build_params()
        stream = AudioStream(
            self.transport,
            target_url,
            params=params,
            chunk_size=chunk_size or self.config.chunk_size,
            platform=self.name,
            identifier=track.id or url,
            media_type=media_type,
            range_start=range_start,
            range_end=range_end,
            timeout=self.config.stream_timeout,
        )
        return await stream.open()

    async def download(
        self,
        identifier: str,
        destination: str | Path | None = None,
        *,
        media_type: str = "audio",
        overwrite: bool = False,
        resume: bool = False,
        progress: ProgressCallback | None = None,
        **options: Any,
    ) -> DownloadResult:
        url = require_non_empty(identifier, "identifier")
        track = await self.get_details(url)
        target_url = track.stream_url or "/download"
        params = (
            None
            if track.stream_url
            else self.transport.build_params({"query": url, "dl_type": media_type})
        )
        if (
            target_url.startswith("/api/stream")
            and self.config.api_key
            and "api_key=" not in target_url
        ):
            params = self.transport.build_params()

        ext = "mp4" if media_type == "video" else "mp3"
        safe_id = re.sub(r"[^a-zA-Z0-9._-]", "_", track.id or self.name)[:100] or self.name
        dest = (
            Path(destination) if destination is not None else Path("downloads") / f"{safe_id}.{ext}"
        )

        return await stream_to_file(
            self.transport,
            target_url,
            dest,
            params=params,
            chunk_size=self.config.chunk_size,
            platform=self.name,
            identifier=track.id or url,
            media_type=media_type,
            overwrite=overwrite,
            resume=resume,
            progress=progress,
            timeout=self.config.stream_timeout,
        )

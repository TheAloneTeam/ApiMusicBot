"""SoundCloud platform adapter using the AloneMusic API with optional yt-dlp fallback."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

from ..exceptions import NotFoundError, UnsupportedOperationError
from ..models import (
    DownloadResult,
    MediaFormat,
    PlatformCapabilities,
    Track,
    format_duration,
    parse_duration_seconds,
)
from ..streaming import ProgressCallback
from .base import require_non_empty
from .generic import APIDelegatedMediaPlatform


class SoundCloudClient(APIDelegatedMediaPlatform):
    """SoundCloud adapter using AloneMusic API with optional ``yt-dlp`` fallback."""

    name = "soundcloud"
    url_patterns = (re.compile(r"soundcloud\.com/", re.IGNORECASE),)
    capabilities = PlatformCapabilities(
        platform="soundcloud",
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
        notes=(
            "Queries AloneMusic API (/api/get) first and optionally falls back to local "
            "yt-dlp if installed (apimusicbot[soundcloud])."
        ),
    )

    async def _ytdlp_info(self, url: str) -> dict[str, Any]:
        try:
            import yt_dlp
        except ImportError as exc:
            raise UnsupportedOperationError(
                "SoundCloud extraction returned 404 from API and optional 'yt-dlp' "
                "dependency is not installed (install with `pip install apimusicbot[soundcloud]`).",
                platform=self.name,
            ) from exc

        def _extract() -> dict[str, Any]:
            with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True}) as ydl:
                info = ydl.extract_info(url, download=False)
            if not isinstance(info, dict):
                raise NotFoundError(
                    f"SoundCloud track not found: {url}", status_code=404, platform=self.name
                )
            return info

        return await asyncio.to_thread(_extract)

    async def get_details(self, identifier: str, **options: Any) -> Track:
        url = require_non_empty(identifier, "identifier")
        try:
            return await super().get_details(url, **options)
        except NotFoundError:
            if not self.config.allow_local_ytdlp_fallback:
                raise
        info = await self._ytdlp_info(url)
        dur_sec = parse_duration_seconds(info.get("duration"))
        formats = [
            MediaFormat(
                format_id=str(f.get("format_id") or "unknown"),
                ext=f.get("ext"),
                quality=str(f.get("format") or ""),
                media_type="audio",
                direct_url=f.get("url"),
                filesize=f.get("filesize"),
                has_audio=True,
            )
            for f in info.get("formats", [])
            if isinstance(f, dict)
        ]
        return Track(
            id=str(info.get("id") or url),
            title=str(info.get("title") or url),
            platform=self.name,
            url=info.get("webpage_url") or url,
            artist=info.get("uploader"),
            duration_seconds=dur_sec,
            duration_text=format_duration(dur_sec),
            thumbnail=info.get("thumbnail"),
            formats=formats,
            stream_url=info.get("url"),
            is_direct_streamable=bool(info.get("url") or formats),
        )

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
        try:
            return await super().download(
                url,
                destination,
                media_type=media_type,
                overwrite=overwrite,
                resume=resume,
                progress=progress,
                **options,
            )
        except NotFoundError:
            if not self.config.allow_local_ytdlp_fallback:
                raise

        try:
            import yt_dlp
        except ImportError as exc:
            raise UnsupportedOperationError(
                "SoundCloud download requires API support or optional 'yt-dlp' "
                "(install with `pip install apimusicbot[soundcloud]`).",
                platform=self.name,
            ) from exc

        dest_dir = Path(destination).parent if destination is not None else Path("downloads")
        dest_dir.mkdir(parents=True, exist_ok=True)
        outtmpl = str(destination) if destination is not None else str(dest_dir / "%(id)s.%(ext)s")

        def _dl() -> Path:
            opts = {
                "outtmpl": outtmpl,
                "format": "bestaudio/best",
                "retries": 3,
                "quiet": True,
                "no_warnings": True,
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
                if destination is not None:
                    return Path(destination)
                return Path(ydl.prepare_filename(info))

        final_path = await asyncio.to_thread(_dl)
        size = final_path.stat().st_size if final_path.exists() else 0
        return DownloadResult(
            path=final_path,
            bytes_written=size,
            total_bytes=size or None,
            platform=self.name,
            identifier=url,
            media_type="audio",
            verified=final_path.exists() and size > 0,
        )

"""YouTube platform adapter backed by the AloneMusic API and Telegram song cache."""

from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path
from typing import Any

from ..exceptions import APIError, NotFoundError, ValidationError
from ..models import (
    DownloadResult,
    LyricsResult,
    MediaFormat,
    PlatformCapabilities,
    Playlist,
    SearchResult,
    Track,
    format_duration,
    parse_duration_seconds,
)
from ..streaming import AudioStream, ProgressCallback, stream_to_file
from .base import BasePlatform, parse_api_get_track, require_non_empty

logger = logging.getLogger("apimusicbot.platforms.youtube")

_YT_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{11}$")
_YT_URL_ID_RE = re.compile(
    r"(?:youtube\.com/(?:[^/]+/.+/|(?:v|e(?:mbed)?)/|shorts/|live/|.*[?&]v=)|youtu\.be/)([^\s\"&?/]{11})"
)
_YT_LIST_ID_RE = re.compile(r"[?&]list=([a-zA-Z0-9_-]+)")


def extract_video_id(value: str) -> str | None:
    """Extract an 11-character YouTube video ID from a URL or bare ID."""
    text = (value or "").strip()
    if not text:
        return None
    if _YT_ID_RE.match(text):
        return text
    match = _YT_URL_ID_RE.search(text)
    return match.group(1) if match else None


def extract_playlist_id(value: str) -> str | None:
    """Extract a YouTube playlist ID from a URL or bare playlist ID."""
    text = (value or "").strip()
    if not text:
        return None
    match = _YT_LIST_ID_RE.search(text)
    if match:
        return match.group(1)
    if re.match(r"^(?:PL|UU|LL|RD|OLAK5uy_)[a-zA-Z0-9_-]{10,}$", text):
        return text
    return None


def clean_youtube_url(url: str) -> str:
    """Strip tracking query parameters such as ``?si=`` while preserving ``v=`` / ``list=``."""
    cleaned = url.strip()
    if "?si=" in cleaned:
        cleaned = cleaned.split("?si=", 1)[0]
    elif "&si=" in cleaned:
        cleaned = cleaned.split("&si=", 1)[0]
    if "&" in cleaned and "youtube.com/watch" in cleaned:
        # Preserve v= parameter without trailing playlist/index noise like Youtube._clean_link
        cleaned = cleaned.split("&", 1)[0]
    return cleaned


class YouTubeClient(BasePlatform):
    """YouTube adapter for search, details, playlists, formats, streaming, and downloads."""

    name = "youtube"
    url_patterns = (
        re.compile(r"(?:https?://)?(?:www\.|m\.|music\.)?youtube\.com/", re.IGNORECASE),
        re.compile(r"(?:https?://)?youtu\.be/", re.IGNORECASE),
    )
    capabilities = PlatformCapabilities(
        platform="youtube",
        search=True,
        details=True,
        playlist=True,
        formats=True,
        stream=True,
        download=True,
        resolve_url=True,
        prefetch=True,
        requires_auth=False,
        direct_media_available=True,
        notes=(
            "Supports full search, metadata, playlists, chunked Range streaming, "
            "and downloads via AloneMusic API."
        ),
    )

    def matches(self, identifier_or_url: str) -> bool:
        text = str(identifier_or_url).strip()
        if _YT_ID_RE.match(text):
            return True
        if extract_playlist_id(text) and "http" not in text:
            return True
        return super().matches(text)

    def _to_watch_url(self, identifier: str) -> str:
        vidid = extract_video_id(identifier)
        if vidid:
            return f"https://www.youtube.com/watch?v={vidid}"
        return clean_youtube_url(identifier)

    async def search(self, query: str, *, limit: int = 10, **options: Any) -> list[SearchResult]:
        q = require_non_empty(query, "query")
        if limit < 1 or limit > 50:
            raise ValidationError("limit must be between 1 and 50.")

        cache_key = f"yt:search:{q}:{limit}"
        if self.cache is not None:
            cached = await self.cache.get(cache_key)
            if cached is not None:
                return list(cached)

        data = await self.transport.get_json(
            "/search",
            params=self.transport.build_params({"query": q, "limit": limit}),
        )
        raw_results = data.get("result")
        if raw_results is None:
            raise APIError(
                "Malformed /search response: missing 'result' field.",
                endpoint="/search",
                platform=self.name,
            )
        if not isinstance(raw_results, list):
            raise APIError(
                "Malformed /search response: 'result' must be a list.",
                endpoint="/search",
                platform=self.name,
            )

        results: list[SearchResult] = []
        for item in raw_results[:limit]:
            if not isinstance(item, dict):
                continue
            vidid = str(item.get("id") or "")
            if not vidid:
                continue
            thumbs = item.get("thumbnails")
            thumb_url: str | None = None
            if isinstance(thumbs, list) and thumbs and isinstance(thumbs[0], dict):
                raw_t = thumbs[0].get("url")
                if raw_t:
                    thumb_url = str(raw_t).split("?")[0]
            dur_text = item.get("duration")
            dur_sec = parse_duration_seconds(dur_text)
            vc = item.get("viewCount")
            views_text = vc.get("short") or vc.get("text") if isinstance(vc, dict) else None
            channel_obj = item.get("channel")
            channel = channel_obj.get("name") if isinstance(channel_obj, dict) else None
            results.append(
                SearchResult(
                    id=vidid,
                    title=str(item.get("title") or vidid),
                    platform=self.name,
                    url=item.get("link") or f"https://www.youtube.com/watch?v={vidid}",
                    duration_seconds=dur_sec,
                    duration_text=str(dur_text)
                    if dur_text is not None
                    else format_duration(dur_sec),
                    thumbnail=thumb_url,
                    published_time=item.get("publishedTime"),
                    views_text=views_text,
                    channel=channel,
                )
            )

        if self.cache is not None:
            await self.cache.set(cache_key, results)
        return results

    async def get_details(
        self,
        identifier: str,
        *,
        extended: bool = False,
        **options: Any,
    ) -> Track:
        raw = require_non_empty(identifier, "identifier")
        link = self._to_watch_url(raw)
        cache_key = f"yt:details:{link}:ext={extended}"
        if self.cache is not None:
            cached = await self.cache.get(cache_key)
            if isinstance(cached, Track):
                return cached

        if extended:
            data = await self.transport.get_json(
                "/api/get",
                params=self.transport.build_params({"url": link}),
            )
            track = parse_api_get_track(data, fallback_url=link)
        else:
            data = await self.transport.get_json(
                "/details",
                params=self.transport.build_params({"link": link}),
            )
            vidid = str(data.get("vidid") or extract_video_id(raw) or raw)
            title = data.get("title")
            if not title:
                raise APIError(
                    "Malformed /details response: missing 'title'.",
                    endpoint="/details",
                    platform=self.name,
                )
            dur_sec = parse_duration_seconds(data.get("duration_sec"))
            dur_min = data.get("duration_min") or format_duration(dur_sec)
            thumb = data.get("thumbnail")
            # Server returns echo placeholder (title == vidid, duration_sec == 0, thumbnail is None)
            # when given an invalid/non-existent 11+ char ID that isn't a real video.
            if title == raw and (dur_sec or 0) == 0 and thumb is None and not _YT_ID_RE.match(raw):
                raise NotFoundError(
                    f"YouTube track not found for identifier: {raw}",
                    status_code=404,
                    endpoint="/details",
                    platform=self.name,
                )
            track = Track(
                id=vidid,
                title=str(title),
                platform=self.name,
                url=data.get("link") or f"https://www.youtube.com/watch?v={vidid}",
                duration_seconds=dur_sec,
                duration_text=str(dur_min) if dur_min is not None else None,
                thumbnail=thumb,
                media_type="audio",
                stream_url=self.build_stream_url(vidid, media_type="audio"),
                is_direct_streamable=True,
            )

        if self.cache is not None:
            await self.cache.set(cache_key, track)
        return track

    async def resolve_url(self, url: str, **options: Any) -> Track:
        raw = require_non_empty(url, "url")
        return await self.get_details(raw, extended=True, **options)

    async def get_playlist(self, identifier: str, *, limit: int = 25, **options: Any) -> Playlist:
        raw = require_non_empty(identifier, "identifier")
        if limit < 1 or limit > 200:
            raise ValidationError("limit must be between 1 and 200.")

        playlist_id = extract_playlist_id(raw)
        if raw.startswith(("http://", "https://")):
            link = clean_youtube_url(raw)
        elif playlist_id:
            link = f"https://www.youtube.com/playlist?list={playlist_id}"
        else:
            link = f"https://www.youtube.com/playlist?list={raw}"
            playlist_id = raw

        cache_key = f"yt:playlist:{link}:{limit}"
        if self.cache is not None:
            cached = await self.cache.get(cache_key)
            if isinstance(cached, Playlist):
                return cached

        data = await self.transport.get_json(
            "/playlist",
            params=self.transport.build_params({"link": link, "limit": limit}),
        )
        videos = data.get("videos")
        if videos is None:
            videos = data.get("tracks") or data.get("result")
        if not isinstance(videos, list):
            raise APIError(
                "Malformed /playlist response: missing 'videos' list.",
                endpoint="/playlist",
                platform=self.name,
            )

        tracks: list[Track] = []
        queries: list[str] = []
        for item in videos[:limit]:
            if isinstance(item, str):
                queries.append(item)
                continue
            if not isinstance(item, dict):
                continue
            vidid = str(item.get("vidid") or item.get("id") or "")
            title = str(item.get("title") or vidid or "Track")
            dur_sec = parse_duration_seconds(item.get("duration_sec") or item.get("duration"))
            dur_text = item.get("duration_min") or format_duration(dur_sec)
            tracks.append(
                Track(
                    id=vidid or title,
                    title=title,
                    platform=self.name,
                    url=f"https://www.youtube.com/watch?v={vidid}" if vidid else None,
                    duration_seconds=dur_sec,
                    duration_text=str(dur_text) if dur_text else None,
                    thumbnail=item.get("thumbnail"),
                    stream_url=self.build_stream_url(vidid, media_type="audio") if vidid else None,
                    is_direct_streamable=bool(vidid),
                )
            )
            queries.append(title)

        playlist = Playlist(
            id=playlist_id or link,
            platform=self.name,
            url=link,
            title=data.get("title"),
            tracks=tracks,
            track_queries=queries,
        )
        if self.cache is not None:
            await self.cache.set(cache_key, playlist)
        return playlist

    async def get_formats(self, identifier: str, **options: Any) -> list[MediaFormat]:
        raw = require_non_empty(identifier, "identifier")
        link = self._to_watch_url(raw)
        cache_key = f"yt:formats:{link}"
        if self.cache is not None:
            cached = await self.cache.get(cache_key)
            if cached is not None:
                return list(cached)

        # 1. Try /formats endpoint (returns 404 on current server, kept for compatibility)
        try:
            data = await self.transport.get_json(
                "/formats",
                params=self.transport.build_params({"link": link}),
            )
            raw_formats = data.get("formats", [])
            if isinstance(raw_formats, list) and raw_formats:
                parsed = [
                    MediaFormat(
                        format_id=str(f.get("format_id") or "unknown"),
                        ext=f.get("ext"),
                        quality=f.get("format"),
                        filesize=f.get("filesize"),
                        note=f.get("format_note"),
                        url=f.get("url"),
                        direct_url=f.get("direct_url"),
                    )
                    for f in raw_formats
                    if isinstance(f, dict)
                ]
                if self.cache is not None:
                    await self.cache.set(cache_key, parsed)
                return parsed
        except NotFoundError:
            pass

        # 2. Try /api/get which returns rich format objects on www.riteshyt.in
        try:
            track = await self.get_details(link, extended=True)
            if track.formats:
                if self.cache is not None:
                    await self.cache.set(cache_key, track.formats)
                return track.formats
        except APIError:
            pass

        # 3. Optional local yt-dlp fallback
        if self.config.allow_local_ytdlp_fallback:
            parsed = await self._extract_formats_ytdlp(link)
            if parsed and self.cache is not None:
                await self.cache.set(cache_key, parsed)
            return parsed

        return []

    async def _extract_formats_ytdlp(self, link: str) -> list[MediaFormat]:
        try:
            import yt_dlp
        except ImportError:
            return []

        def _extract() -> list[MediaFormat]:
            opts = {"quiet": True, "no_warnings": True}
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(link, download=False)
            out: list[MediaFormat] = []
            for f in (info or {}).get("formats", []):
                if "dash" in str(f.get("format", "")).lower():
                    continue
                out.append(
                    MediaFormat(
                        format_id=str(f.get("format_id") or "unknown"),
                        ext=f.get("ext"),
                        quality=f.get("format"),
                        media_type="video" if f.get("vcodec") not in (None, "none") else "audio",
                        filesize=f.get("filesize"),
                        width=f.get("width"),
                        height=f.get("height"),
                        has_audio=f.get("acodec") not in (None, "none"),
                        note=f.get("format_note"),
                    )
                )
            return out

        return await asyncio.to_thread(_extract)

    def _stream_target(
        self,
        identifier: str,
        *,
        media_type: str = "audio",
        prefer_fast_endpoint: bool = True,
    ) -> tuple[str, dict[str, Any] | None, str]:
        if media_type not in ("audio", "video"):
            raise ValidationError("media_type must be 'audio' or 'video'.")
        vidid = extract_video_id(identifier)
        ext = "mp4" if media_type == "video" else "mp3"
        if prefer_fast_endpoint and vidid and self.config.api_key:
            # Fast CDN / Telegram-backed song DB path from Youtube.py
            return f"/downloads/{self.config.api_key}/{vidid}.{ext}", None, vidid
        query_val = vidid or clean_youtube_url(identifier)
        params = self.transport.build_params({"query": query_val, "dl_type": media_type})
        return "/download", params, query_val

    def build_stream_url(
        self,
        identifier: str,
        *,
        media_type: str = "audio",
        prefer_fast_endpoint: bool = True,
    ) -> str:
        """Build the streaming URL matching AloneMusic's ``download_assistant`` convention."""
        path, params, _ = self._stream_target(
            identifier,
            media_type=media_type,
            prefer_fast_endpoint=prefer_fast_endpoint,
        )
        base = self.transport.build_url(path)
        if not params:
            return base
        from urllib.parse import urlencode

        return f"{base}?{urlencode(params)}"

    async def get_stream(
        self,
        identifier: str,
        *,
        media_type: str = "audio",
        range_start: int | None = None,
        range_end: int | None = None,
        chunk_size: int | None = None,
        prefer_fast_endpoint: bool = True,
        prefetch: bool = False,
        **options: Any,
    ) -> AudioStream:
        raw = require_non_empty(identifier, "identifier")
        path, params, target_id = self._stream_target(
            raw,
            media_type=media_type,
            prefer_fast_endpoint=prefer_fast_endpoint,
        )
        if prefetch:
            await self.prefetch(raw, media_type=media_type)

        stream = AudioStream(
            self.transport,
            path,
            params=params,
            chunk_size=chunk_size or self.config.chunk_size,
            platform=self.name,
            identifier=target_id,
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
        prefer_fast_endpoint: bool = True,
        **options: Any,
    ) -> DownloadResult:
        raw = require_non_empty(identifier, "identifier")
        path, params, target_id = self._stream_target(
            raw,
            media_type=media_type,
            prefer_fast_endpoint=prefer_fast_endpoint,
        )
        ext = "mp4" if media_type == "video" else "mp3"
        safe_id = re.sub(r"[^a-zA-Z0-9._-]", "_", target_id)[:120] or "track"
        dest = (
            Path(destination) if destination is not None else Path("downloads") / f"{safe_id}.{ext}"
        )

        return await stream_to_file(
            self.transport,
            path,
            dest,
            params=params,
            chunk_size=self.config.chunk_size,
            platform=self.name,
            identifier=target_id,
            media_type=media_type,
            overwrite=overwrite,
            resume=resume,
            progress=progress,
            timeout=self.config.stream_timeout,
        )

    async def prefetch(self, identifier: str, *, media_type: str = "audio", **options: Any) -> bool:
        raw = require_non_empty(identifier, "identifier")
        if media_type not in ("audio", "video"):
            raise ValidationError("media_type must be 'audio' or 'video'.")
        target = extract_video_id(raw) or clean_youtube_url(raw)
        data = await self.transport.get_json(
            "/download",
            params=self.transport.build_params(
                {"query": target, "dl_type": media_type, "prefetch": "true"}
            ),
        )
        return str(data.get("status", "")).lower() in (
            "prefetching",
            "cached",
            "ok",
            "ready",
        ) or bool(data)

    async def prefetch_bulk(
        self,
        identifiers: list[str],
        *,
        media_type: str = "audio",
        **options: Any,
    ) -> dict[str, Any]:
        if not identifiers:
            raise ValidationError("identifiers must be a non-empty list.")
        if media_type not in ("audio", "video"):
            raise ValidationError("media_type must be 'audio' or 'video'.")
        cleaned = [
            extract_video_id(i.strip()) or clean_youtube_url(i.strip())
            for i in identifiers
            if i and i.strip()
        ]
        if not cleaned:
            raise ValidationError("identifiers must contain at least one non-empty value.")
        return await self.transport.post_json(
            "/prefetch_bulk",
            params=self.transport.build_params(),
            json_body={"queries": cleaned, "dl_type": media_type},
        )

    async def get_mix(self, query_or_id: str, *, limit: int = 15) -> list[SearchResult]:
        q = require_non_empty(query_or_id, "query_or_id")
        data = await self.transport.get_json(
            "/api/mix",
            params=self.transport.build_params({"query": q, "limit": limit}),
        )
        raw_results = data.get("result", [])
        if not isinstance(raw_results, list):
            return []
        results: list[SearchResult] = []
        for item in raw_results[:limit]:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            vidid = str(item["id"])
            thumbs = item.get("thumbnails")
            thumb = (
                thumbs[0].get("url", "").split("?")[0]
                if isinstance(thumbs, list) and thumbs
                else None
            )
            dur_text = item.get("duration")
            results.append(
                SearchResult(
                    id=vidid,
                    title=str(item.get("title") or vidid),
                    platform=self.name,
                    url=f"https://www.youtube.com/watch?v={vidid}",
                    duration_seconds=parse_duration_seconds(dur_text),
                    duration_text=str(dur_text) if dur_text else None,
                    thumbnail=thumb or None,
                )
            )
        return results

    async def get_lyrics(self, query: str) -> LyricsResult:
        q = require_non_empty(query, "query")
        data = await self.transport.get_json(
            "/api/lyrics",
            params=self.transport.build_params({"q": q}),
        )
        return LyricsResult(
            title=str(data.get("title") or q),
            artist=data.get("artist"),
            synced_lyrics=data.get("syncedLyrics"),
            plain_lyrics=data.get("plainLyrics") or data.get("lyrics"),
        )

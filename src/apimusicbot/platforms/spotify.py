"""Spotify metadata and preview adapter (no direct full-track DRM stream)."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from ..exceptions import APIError, NotFoundError, UnsupportedOperationError
from ..models import (
    MediaFormat,
    PlatformCapabilities,
    Playlist,
    Track,
    format_duration,
    parse_duration_seconds,
)
from ..streaming import AudioStream
from .base import BasePlatform, parse_api_get_track, require_non_empty

_SPOTIFY_URL_RE = re.compile(
    r"^(?:https?://(?:open|music)\.spotify\.com/|spotify:(?:track|album|playlist|artist):)",
    re.IGNORECASE,
)


def _spotify_embed_url(url: str) -> str:
    if url.startswith("spotify:"):
        parts = url.split(":")
        if len(parts) >= 3:
            return f"https://open.spotify.com/embed/{parts[1]}/{parts[2]}"
    if "/embed/" in url:
        return url
    return re.sub(
        r"https?://(?:open|music)\.spotify\.com/",
        "https://open.spotify.com/embed/",
        url,
        flags=re.IGNORECASE,
    )


class SpotifyClient(BasePlatform):
    """Spotify adapter for metadata, playlists/albums/artists, and optional 30s previews.

    Spotify links do not supply directly downloadable full-track audio streams.
    Use :meth:`get_preview_stream` for official 30s previews when available, or
    search/resolve the track on :class:`~apimusicbot.YouTube` when audio playback
    is desired.
    """

    name = "spotify"
    url_patterns = (
        re.compile(r"(?:open\.|music\.)?spotify\.com/", re.IGNORECASE),
        re.compile(r"^spotify:(?:track|album|playlist|artist):", re.IGNORECASE),
    )
    capabilities = PlatformCapabilities(
        platform="spotify",
        search=False,
        details=True,
        playlist=True,
        formats=True,
        stream=False,
        download=False,
        resolve_url=True,
        prefetch=False,
        requires_auth=False,
        direct_media_available=False,
        notes=(
            "Provides metadata, playlists, and optional 30s official MP3 previews. "
            "Full-track direct audio streaming/downloading from Spotify is not supported."
        ),
    )

    def _get_spotipy(self) -> Any | None:
        if not (self.config.spotify_client_id and self.config.spotify_client_secret):
            return None
        try:
            import spotipy
            from spotipy.oauth2 import SpotifyClientCredentials
        except ImportError:
            return None
        creds = SpotifyClientCredentials(
            client_id=self.config.spotify_client_id,
            client_secret=self.config.spotify_client_secret,
        )
        return spotipy.Spotify(client_credentials_manager=creds)

    async def _scrape_embed(self, url: str) -> dict[str, Any]:
        embed_url = _spotify_embed_url(url)
        client = await self.transport.get_client()
        resp = await client.get(embed_url, timeout=self.config.read_timeout)
        if resp.status_code >= 400:
            raise NotFoundError(
                f"Spotify embed returned HTTP {resp.status_code}",
                status_code=resp.status_code,
                endpoint=embed_url,
                platform=self.name,
            )
        match = re.search(
            r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
            resp.text,
            re.DOTALL,
        )
        if not match:
            raise APIError("Unable to parse Spotify embed metadata.", platform=self.name)
        data = json.loads(match.group(1))
        entity = (
            data.get("props", {})
            .get("pageProps", {})
            .get("state", {})
            .get("data", {})
            .get("entity")
        )
        if not isinstance(entity, dict):
            raise NotFoundError(
                "Spotify entity not found in embed payload.", status_code=404, platform=self.name
            )
        return entity

    async def get_details(self, identifier: str, **options: Any) -> Track:
        url = require_non_empty(identifier, "identifier")
        cache_key = f"sp:details:{url}"
        if self.cache is not None:
            cached = await self.cache.get(cache_key)
            if isinstance(cached, Track):
                return cached

        # 1. Try AloneMusic API /api/get first
        try:
            data = await self.transport.get_json(
                "/api/get",
                params=self.transport.build_params({"url": url}),
            )
            track = parse_api_get_track(data, fallback_url=url)
            track.is_direct_streamable = False
            if self.cache is not None:
                await self.cache.set(cache_key, track)
            return track
        except NotFoundError:
            pass

        # 2. Optional spotipy fallback
        sp = self._get_spotipy()
        if sp is not None:
            try:
                raw = await asyncio.to_thread(sp.track, url)
                artists = [
                    a.get("name")
                    for a in raw.get("artists", [])
                    if a.get("name") and "Various Artists" not in a.get("name", "")
                ]
                artist_str = ", ".join(artists) or None
                title = str(raw.get("name") or url)
                dur_sec = int(raw.get("duration_ms", 0) // 1000) or None
                images = raw.get("album", {}).get("images", [])
                thumb = images[0].get("url") if images else None
                preview_url = raw.get("preview_url")
                formats = (
                    [
                        MediaFormat(
                            format_id="spotify_preview",
                            ext="mp3",
                            quality="96-128kbps Preview",
                            media_type="audio",
                            direct_url=preview_url,
                            has_audio=True,
                        )
                    ]
                    if preview_url
                    else []
                )
                track = Track(
                    id=str(raw.get("id") or url),
                    title=title,
                    platform=self.name,
                    url=raw.get("external_urls", {}).get("spotify") or url,
                    artist=artist_str,
                    album=raw.get("album", {}).get("name"),
                    duration_seconds=dur_sec,
                    duration_text=format_duration(dur_sec),
                    thumbnail=thumb,
                    preview_url=preview_url,
                    formats=formats,
                    is_direct_streamable=False,
                    source_query=f"{title} {artist_str or ''}".strip(),
                )
                if self.cache is not None:
                    await self.cache.set(cache_key, track)
                return track
            except Exception:
                pass

        # 3. Async embed fallback
        entity = await self._scrape_embed(url)
        title = str(entity.get("title") or entity.get("name") or url)
        artists = [
            a.get("name")
            for a in entity.get("artists", [])
            if isinstance(a, dict) and a.get("name") and "Various Artists" not in a.get("name", "")
        ]
        artist_str = ", ".join(artists) or (entity.get("subtitle") or None)
        dur_ms = entity.get("duration")
        dur_sec = int(dur_ms // 1000) if isinstance(dur_ms, (int, float)) else None
        preview_url = (entity.get("audioPreview") or {}).get("url")
        track = Track(
            id=str(entity.get("id") or url.rstrip("/").split("/")[-1].split("?")[0]),
            title=title,
            platform=self.name,
            url=url,
            artist=artist_str,
            duration_seconds=dur_sec,
            duration_text=format_duration(dur_sec),
            preview_url=preview_url,
            is_direct_streamable=False,
            source_query=f"{title} {artist_str or ''}".strip(),
        )
        if self.cache is not None:
            await self.cache.set(cache_key, track)
        return track

    async def get_formats(self, identifier: str, **options: Any) -> list[MediaFormat]:
        track = await self.get_details(identifier, **options)
        return list(track.formats)

    async def get_preview_stream(
        self,
        identifier: str,
        *,
        chunk_size: int | None = None,
    ) -> AudioStream:
        """Open a chunked stream for Spotify's official 30s preview MP3, if available."""
        track = await self.get_details(identifier)
        preview = track.preview_url
        if not preview:
            raise UnsupportedOperationError(
                "No official preview URL is available for this Spotify track.",
                platform=self.name,
            )
        stream = AudioStream(
            self.transport,
            preview,
            chunk_size=chunk_size or self.config.chunk_size,
            platform=self.name,
            identifier=track.id,
            media_type="audio",
            timeout=self.config.stream_timeout,
        )
        return await stream.open()

    async def get_playlist(self, identifier: str, *, limit: int = 25, **options: Any) -> Playlist:
        url = require_non_empty(identifier, "identifier")
        playlist_id = url.rstrip("/").split("/")[-1].split("?")[0]
        cache_key = f"sp:playlist:{url}:{limit}"
        if self.cache is not None:
            cached = await self.cache.get(cache_key)
            if isinstance(cached, Playlist):
                return cached

        # 1. Try API /playlist (verified working on Spotify playlists)
        try:
            data = await self.transport.get_json(
                "/playlist",
                params=self.transport.build_params({"link": url, "limit": limit}),
            )
            raw_items = data.get("videos") or data.get("tracks") or data.get("result") or []
            if isinstance(raw_items, list) and raw_items:
                tracks: list[Track] = []
                queries: list[str] = []
                for item in raw_items[:limit]:
                    if isinstance(item, str):
                        queries.append(item)
                        continue
                    if not isinstance(item, dict):
                        continue
                    title = str(item.get("title") or item.get("name") or "")
                    artist = item.get("artist")
                    vidid = item.get("vidid") or item.get("id")
                    dur_sec = parse_duration_seconds(
                        item.get("duration_sec") or item.get("duration")
                    )
                    tracks.append(
                        Track(
                            id=str(vidid or title),
                            title=title or str(vidid),
                            platform="youtube" if item.get("vidid") else self.name,
                            artist=artist,
                            duration_seconds=dur_sec,
                            duration_text=item.get("duration_min") or format_duration(dur_sec),
                            thumbnail=item.get("thumbnail"),
                            is_direct_streamable=bool(item.get("vidid")),
                            source_query=f"{title} {artist or ''}".strip(),
                        )
                    )
                    if title:
                        queries.append(f"{title} {artist or ''}".strip())
                pl = Playlist(
                    id=str(data.get("id") or playlist_id),
                    platform=self.name,
                    url=url,
                    title=data.get("title"),
                    tracks=tracks,
                    track_queries=queries,
                )
                if self.cache is not None:
                    await self.cache.set(cache_key, pl)
                return pl
        except APIError:
            pass

        # 2. Optional spotipy or embed fallback
        queries = []
        sp = self._get_spotipy()
        if sp is not None:
            try:
                if "album" in url:
                    res = await asyncio.to_thread(sp.album, url)
                    playlist_id = res.get("id", playlist_id)
                    items = res.get("tracks", {}).get("items", [])
                elif "artist" in url:
                    res = await asyncio.to_thread(sp.artist_top_tracks, url)
                    items = res.get("tracks", [])
                else:
                    res = await asyncio.to_thread(sp.playlist, url)
                    playlist_id = res.get("id", playlist_id)
                    items = [i.get("track") or {} for i in res.get("tracks", {}).get("items", [])]
                for item in items[:limit]:
                    name = item.get("name") or ""
                    artists = [
                        a.get("name", "")
                        for a in item.get("artists", [])
                        if a.get("name") and "Various Artists" not in a.get("name", "")
                    ]
                    text = f"{name} {' '.join(artists)}".strip()
                    if text:
                        queries.append(text)
            except Exception:
                queries = []

        if not queries:
            entity = await self._scrape_embed(url)
            playlist_id = str(entity.get("id") or playlist_id)
            for item in entity.get("trackList", [])[:limit]:
                t_title = item.get("title", "")
                t_sub = (item.get("subtitle") or "").replace("\xa0", " ")
                text = f"{t_title} {t_sub}".strip()
                if text:
                    queries.append(text)

        pl = Playlist(id=playlist_id, platform=self.name, url=url, track_queries=queries)
        if self.cache is not None:
            await self.cache.set(cache_key, pl)
        return pl

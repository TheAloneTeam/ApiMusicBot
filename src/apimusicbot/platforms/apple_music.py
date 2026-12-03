"""Apple Music metadata and playlist adapter (no direct audio stream)."""

from __future__ import annotations

import re
import urllib.parse
from typing import Any

from ..exceptions import NotFoundError
from ..models import PlatformCapabilities, Playlist, Track, format_duration, parse_duration_seconds
from .base import BasePlatform, parse_api_get_track, require_non_empty

_META_TAG_RE = re.compile(
    r'<meta[^>]+(?:property|name)=["\']([^"\']+)["\'][^>]+content=["\']([^"\']*)["\']',
    re.IGNORECASE,
)


class AppleMusicClient(BasePlatform):
    """Apple Music adapter providing metadata and playlist resolution only."""

    name = "applemusic"
    url_patterns = (re.compile(r"(?:music|itunes)\.apple\.com/", re.IGNORECASE),)
    capabilities = PlatformCapabilities(
        platform="applemusic",
        search=False,
        details=True,
        playlist=True,
        formats=False,
        stream=False,
        download=False,
        resolve_url=True,
        prefetch=False,
        requires_auth=False,
        direct_media_available=False,
        notes=(
            "Provides metadata and playlist track listings only. "
            "Apple Music does not supply directly downloadable audio streams."
        ),
    )

    async def _fetch_html(self, url: str) -> str | None:
        client = await self.transport.get_client()
        try:
            resp = await client.get(url, timeout=self.config.read_timeout)
            if resp.status_code == 200:
                return resp.text
        except Exception:
            return None
        return None

    async def get_details(self, identifier: str, **options: Any) -> Track:
        url = require_non_empty(identifier, "identifier")
        cache_key = f"am:details:{url}"
        if self.cache is not None:
            cached = await self.cache.get(cache_key)
            if isinstance(cached, Track):
                return cached

        # 1. Try API /api/get first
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

        # 2. Fallback to HTML OpenGraph tags (matching AloneMusic/platforms/Apple.py)
        html = await self._fetch_html(url)
        title: str | None = None
        if html:
            try:
                from bs4 import BeautifulSoup

                soup = BeautifulSoup(html, "html.parser")
                for tag in soup.find_all("meta"):
                    if tag.get("property") in ("og:title", "twitter:title") and tag.get("content"):
                        title = str(tag["content"]).strip()
                        break
            except ImportError:
                for prop, content in _META_TAG_RE.findall(html):
                    if prop in ("og:title", "twitter:title") and content:
                        title = content.strip()
                        break

        if not title:
            parsed = urllib.parse.urlparse(url)
            parts = [p for p in parsed.path.split("/") if p]
            if parts:
                slug = (
                    parts[1]
                    if len(parts) > 1 and parts[0] in ("in", "us", "gb", "ca", "au", "jp")
                    else parts[0]
                )
                title = slug.replace("-", " ").strip()

        if not title:
            raise NotFoundError(
                f"Unable to extract Apple Music metadata for {url}",
                status_code=404,
                platform=self.name,
            )

        track_id = url.rstrip("/").split("/")[-1].split("?")[0]
        track = Track(
            id=track_id,
            title=title,
            platform=self.name,
            url=url,
            is_direct_streamable=False,
            source_query=title,
        )
        if self.cache is not None:
            await self.cache.set(cache_key, track)
        return track

    async def get_playlist(self, identifier: str, *, limit: int = 25, **options: Any) -> Playlist:
        url = require_non_empty(identifier, "identifier")
        clean_url = url.split("?")[0].rstrip("/")
        playlist_id = clean_url.split("/")[-1] or url
        cache_key = f"am:playlist:{url}:{limit}"
        if self.cache is not None:
            cached = await self.cache.get(cache_key)
            if isinstance(cached, Playlist):
                return cached

        # 1. Try API /playlist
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
                    elif isinstance(item, dict):
                        title = str(item.get("title") or item.get("name") or "")
                        vidid = item.get("vidid") or item.get("id")
                        dur_sec = parse_duration_seconds(
                            item.get("duration_sec") or item.get("duration")
                        )
                        tracks.append(
                            Track(
                                id=str(vidid or title),
                                title=title,
                                platform="youtube" if item.get("vidid") else self.name,
                                duration_seconds=dur_sec,
                                duration_text=item.get("duration_min") or format_duration(dur_sec),
                                thumbnail=item.get("thumbnail"),
                                is_direct_streamable=bool(item.get("vidid")),
                                source_query=title,
                            )
                        )
                        if title:
                            queries.append(title)
                pl = Playlist(
                    id=str(data.get("id") or playlist_id),
                    platform=self.name,
                    url=url,
                    tracks=tracks,
                    track_queries=queries,
                )
                if self.cache is not None:
                    await self.cache.set(cache_key, pl)
                return pl
        except Exception:
            pass

        # 2. Fallback to HTML music:song meta tags
        html = await self._fetch_html(url)
        queries = []
        if html:
            try:
                from bs4 import BeautifulSoup

                soup = BeautifulSoup(html, "html.parser")
                for item in soup.find_all("meta", attrs={"property": "music:song"}):
                    content = str(item.get("content") or "")
                    if "album/" in content:
                        queries.append(
                            content.split("album/", 1)[1].split("/", 1)[0].replace("-", " ")
                        )
                    elif content:
                        queries.append(content)
            except ImportError:
                for prop, content in _META_TAG_RE.findall(html):
                    if prop == "music:song" and content:
                        if "album/" in content:
                            queries.append(
                                content.split("album/", 1)[1].split("/", 1)[0].replace("-", " ")
                            )
                        else:
                            queries.append(content)

        pl = Playlist(id=playlist_id, platform=self.name, url=url, track_queries=queries[:limit])
        if self.cache is not None:
            await self.cache.set(cache_key, pl)
        return pl

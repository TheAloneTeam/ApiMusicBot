"""Tests for YouTube adapter: search, details, playlist, formats, prefetch."""

from __future__ import annotations

import json

import httpx
import pytest
from tests.conftest import make_mock_bot

from apimusicbot import NotFoundError, ValidationError


async def test_youtube_search_details_and_playlist() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if path == "/search":
            return httpx.Response(
                200,
                json={
                    "result": [
                        {
                            "id": "O5gwxm3NxFU",
                            "title": "Best Of Arijit Singh",
                            "duration": "1:00:52",
                            "publishedTime": "2 years ago",
                            "viewCount": {"short": "80M views"},
                            "thumbnails": [
                                {"url": "https://i.ytimg.com/vi/O5gwxm3NxFU/hq720.jpg?sqp=1"}
                            ],
                        }
                    ]
                },
            )
        if path == "/details":
            return httpx.Response(
                200,
                json={
                    "title": "Tum Hi Ho",
                    "duration_min": "04:22",
                    "duration_sec": 262,
                    "thumbnail": "https://i.ytimg.com/vi/Umqb9KENgmk/hqdefault.jpg",
                    "vidid": "Umqb9KENgmk",
                    "link": "https://youtu.be/Umqb9KENgmk",
                },
            )
        if path == "/playlist":
            return httpx.Response(
                200,
                json={
                    "videos": [
                        {
                            "vidid": "Umqb9KENgmk",
                            "title": "Tum Hi Ho",
                            "duration_min": "04:22",
                            "duration_sec": 262,
                            "thumbnail": "https://i.ytimg.com/vi/Umqb9KENgmk/hqdefault.jpg",
                        },
                        {
                            "vidid": "dQw4w9WgXcQ",
                            "title": "Never Gonna Give You Up",
                            "duration_min": "03:34",
                            "duration_sec": 214,
                        },
                    ]
                },
            )
        if path == "/api/lyrics":
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "title": "Tum Hi Ho",
                    "artist": "Arijit Singh",
                    "syncedLyrics": "[00:11.20] Hum tere bin",
                },
            )
        return httpx.Response(404, json={"detail": "Not Found"})

    async with make_mock_bot(handler) as music:
        results = await music.search("Arijit Singh", limit=5)
        assert len(results) == 1
        assert results[0].duration_seconds == 3652
        assert results[0].views_text == "80M views"

        track = await music.get_details("https://www.youtube.com/watch?v=Umqb9KENgmk&si=abc")
        assert track.id == "Umqb9KENgmk"
        assert track.duration_seconds == 262
        assert track.is_direct_streamable is True
        assert "/downloads/test_api_key_123456/Umqb9KENgmk.mp3" in (track.stream_url or "")

        pl = await music.get_playlist(
            "https://www.youtube.com/playlist?list=PL1234567890abcd", limit=10
        )
        assert len(pl) == 2
        assert pl.tracks[0].id == "Umqb9KENgmk"

        lyrics = await music.get_lyrics("Tum Hi Ho")
        assert lyrics.artist == "Arijit Singh"
        assert "Hum tere bin" in (lyrics.synced_lyrics or "")


async def test_youtube_formats_fallback_to_api_get_and_prefetch_bulk() -> None:
    seen_bulk: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/formats":
            return httpx.Response(404, json={"detail": "Not Found"})
        if req.url.path == "/api/get":
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "platform": "youtube",
                    "id": "dQw4w9WgXcQ",
                    "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                    "title": "Rick Astley",
                    "duration": 214,
                    "formats": [
                        {
                            "format_id": "140",
                            "type": "audio",
                            "ext": "m4a",
                            "quality": "128kbps",
                            "bitrate": 128,
                            "filesize": 3431190,
                            "has_audio": True,
                        }
                    ],
                },
            )
        if req.url.path == "/prefetch_bulk":
            seen_bulk.append(json.loads(req.content.decode()))
            return httpx.Response(200, json={"status": "bulk prefetching started", "count": 2})
        return httpx.Response(404)

    async with make_mock_bot(handler, allow_local_ytdlp_fallback=False) as music:
        formats = await music.get_formats("dQw4w9WgXcQ")
        assert len(formats) == 1
        assert formats[0].format_id == "140"
        assert formats[0].ext == "m4a"

        bulk_res = await music.prefetch_bulk(["dQw4w9WgXcQ", "https://youtu.be/Umqb9KENgmk"])
        assert bulk_res["count"] == 2
        assert seen_bulk[0]["queries"] == ["dQw4w9WgXcQ", "Umqb9KENgmk"]


async def test_youtube_echo_not_found_and_validation() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "title": "nonexistent_slug_value",
                "duration_min": "00:00",
                "duration_sec": 0,
                "thumbnail": None,
                "vidid": "nonexistent_slug_value",
            },
        )

    async with make_mock_bot(handler) as music:
        with pytest.raises(ValidationError):
            await music.search("   ")
        with pytest.raises(NotFoundError):
            await music.get_details("nonexistent_slug_value", platform="youtube")

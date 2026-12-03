"""Tests for platform URL detection, capability flags, and multi-platform adapters."""

from __future__ import annotations

import asyncio
import builtins
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from tests.conftest import make_mock_bot

from apimusicbot import (
    AuthenticationError,
    NotFoundError,
    UnsupportedOperationError,
    UnsupportedPlatformError,
)


async def test_platform_url_detection_and_capabilities() -> None:
    async with make_mock_bot(lambda r: httpx.Response(404)) as music:
        assert music.detect_platform("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "youtube"
        assert music.detect_platform("https://youtu.be/dQw4w9WgXcQ") == "youtube"
        assert music.detect_platform("dQw4w9WgXcQ") == "youtube"
        assert (
            music.detect_platform("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT")
            == "spotify"
        )
        assert (
            music.detect_platform("https://music.apple.com/us/album/song/123?i=456") == "applemusic"
        )
        assert music.detect_platform("https://www.instagram.com/reel/abc123/") == "instagram"
        assert music.detect_platform("https://t.me/somechannel/42") == "telegram"
        assert music.detect_platform("https://soundcloud.com/artist/track") == "soundcloud"
        assert music.detect_platform("https://www.jiosaavn.com/song/foo/bar") == "jiosaavn"

        with pytest.raises(UnsupportedPlatformError):
            music.detect_platform("https://example.invalid/unknown-media")

        yt_caps = music.get_capabilities("youtube")
        sp_caps = music.get_capabilities("spotify")
        am_caps = music.get_capabilities("applemusic")
        assert yt_caps.stream is True and yt_caps.download is True
        assert sp_caps.details is True and sp_caps.stream is False and sp_caps.download is False
        assert am_caps.details is True and am_caps.stream is False and am_caps.download is False


async def test_spotify_metadata_preview_and_unsupported_direct_download() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/get":
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "platform": "spotify",
                    "id": "4cOdK2wGLETKBW3PvgPWqT",
                    "url": "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT",
                    "title": "Rick Astley - Never Gonna Give You Up",
                    "author": {"name": "Rick Astley"},
                    "duration": 213.57,
                    "media_type": "audio",
                    "formats": [
                        {
                            "format_id": "spotify_preview_128k",
                            "type": "audio",
                            "direct_url": "https://p.scdn.co/mp3-preview/sample.mp3",
                            "quality": "128kbps MP3 (Official 30s Preview)",
                            "ext": "mp3",
                            "bitrate": 128,
                            "has_audio": True,
                        }
                    ],
                },
            )
        if req.url.path == "/playlist":
            return httpx.Response(
                200,
                json={
                    "videos": [
                        {
                            "vidid": "HQoB61gvVOw",
                            "title": "Babydoll",
                            "duration_min": "3:10",
                            "duration_sec": 190,
                        }
                    ]
                },
            )
        if "p.scdn.co" in str(req.url):
            return httpx.Response(
                200, content=b"MP3PREVIEW", headers={"Content-Type": "audio/mpeg"}
            )
        return httpx.Response(404)

    async with make_mock_bot(handler) as music:
        track = await music.resolve_url("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT")
        assert track.platform == "spotify"
        assert track.is_direct_streamable is False
        assert track.preview_url == "https://p.scdn.co/mp3-preview/sample.mp3"

        async with await music.spotify.get_preview_stream(
            "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT"
        ) as stream:
            chunks = [c async for c in stream.iter_chunks()]
            assert b"".join(chunks) == b"MP3PREVIEW"

        pl = await music.get_playlist("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
        assert len(pl) == 1

        with pytest.raises(UnsupportedOperationError):
            await music.download("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT")
        with pytest.raises(UnsupportedOperationError):
            await music.get_stream("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT")


async def test_apple_music_metadata_fallback_without_bs4(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = builtins.__import__

    def fake_import(name: str, *args, **kwargs):
        if name == "bs4":
            raise ImportError("bs4 not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/get":
            return httpx.Response(404, json={"detail": "Not found"})
        if "music.apple.com" in str(req.url):
            return httpx.Response(
                200,
                text=(
                    '<html><head><meta property="og:title" '
                    'content="Kesariya - Pritam"></head></html>'
                ),
            )
        return httpx.Response(404)

    async with make_mock_bot(handler) as music:
        track = await music.get_details("https://music.apple.com/in/album/kesariya/12345")
        assert track.platform == "applemusic"
        assert track.title == "Kesariya - Pritam"
        assert track.is_direct_streamable is False

        with pytest.raises(UnsupportedOperationError):
            await music.get_stream("https://music.apple.com/in/album/kesariya/12345")


async def test_instagram_failure_does_not_fabricate_results() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            404, json={"detail": "Platform extractor returned no results for URL"}
        )

    async with make_mock_bot(handler) as music:
        with pytest.raises(NotFoundError):
            await music.get_details("https://www.instagram.com/reel/private123/")


async def test_telegram_requires_auth_client_or_uses_provided_client(tmp_path: Path) -> None:
    async with make_mock_bot(lambda r: httpx.Response(404)) as music:
        resolved = await music.resolve_url("https://t.me/musicchannel/42")
        assert resolved.platform == "telegram"
        assert resolved.extra == {"chat": "musicchannel", "message_id": 42}

        with pytest.raises(AuthenticationError):
            await music.download("https://t.me/musicchannel/42", tmp_path / "song.ogg")

    class FakeTGClient:
        async def get_messages(self, chat, msg_id):
            return SimpleNamespace(
                empty=False,
                audio=SimpleNamespace(
                    file_unique_id="uniq42",
                    file_name="track.mp3",
                    title="TG Track",
                    performer="TG Artist",
                    duration=120,
                    file_size=11,
                ),
                voice=None,
                video=None,
                document=None,
            )

        async def download_media(self, msg, file_name: str, progress=None):
            await asyncio.to_thread(Path(file_name).write_bytes, b"TG_AUDIO_OK")
            if progress:
                await progress(11, 11)
            return file_name

    async with make_mock_bot(lambda r: httpx.Response(404)) as music:
        dest = tmp_path / "tg_track.mp3"
        seen_progress: list[tuple[int, int | None]] = []

        def on_prog(cur: int, tot: int | None) -> None:
            seen_progress.append((cur, tot))

        res = await music.telegram.download(
            "https://t.me/musicchannel/42",
            dest,
            telegram_client=FakeTGClient(),
            progress=on_prog,
        )
        assert res.verified is True
        assert dest.read_bytes() == b"TG_AUDIO_OK"
        assert seen_progress == [(11, 11)]


async def test_soundcloud_missing_optional_ytdlp_error(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = builtins.__import__

    def fake_import(name: str, *args, **kwargs):
        if name == "yt_dlp":
            raise ImportError("No module named 'yt_dlp'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"detail": "Not found"})

    async with make_mock_bot(handler) as music:
        with pytest.raises(UnsupportedOperationError, match="yt-dlp"):
            await music.get_details("https://soundcloud.com/artist/track")

"""Live integration tests against the AloneMusic API (opt-in via `-m integration`)."""

from __future__ import annotations

from pathlib import Path

import pytest

from apimusicbot import MusicBot

pytestmark = pytest.mark.integration


async def test_live_search_details_playlist_and_stream(tmp_path: Path) -> None:
    async with MusicBot() as music:
        results = await music.search("Arijit Singh", limit=2)
        assert len(results) >= 1
        assert results[0].id

        track = await music.get_details("dQw4w9WgXcQ")
        assert track.id == "dQw4w9WgXcQ"
        assert track.title
        assert (track.duration_seconds or 0) > 0

        # Chunked HTTP Range streaming (first 1024 bytes only, no full-file RAM buffer)
        async with await music.get_stream("dQw4w9WgXcQ", range_start=0, range_end=1023) as stream:
            assert stream.is_partial is True
            assert (stream.total_size or 0) > 1024
            data = b"".join([chunk async for chunk in stream.iter_chunks()])
            assert len(data) == 1024

        # Full verified disk download
        out_file = tmp_path / "rick.mp3"
        dl = await music.download("dQw4w9WgXcQ", out_file)
        assert dl.verified is True
        assert dl.bytes_written > 100_000
        assert out_file.exists()


async def test_live_spotify_metadata_and_prefetch_bulk() -> None:
    async with MusicBot() as music:
        sp_track = await music.resolve_url("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT")
        assert sp_track.platform == "spotify"
        assert "Never Gonna Give You Up" in sp_track.title
        assert sp_track.is_direct_streamable is False

        bulk = await music.prefetch_bulk(["dQw4w9WgXcQ"])
        assert "status" in bulk

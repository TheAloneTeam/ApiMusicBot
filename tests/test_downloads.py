"""Tests for verified disk downloads, progress, resume, and partial cleanup."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest
from tests.conftest import TrackingAsyncByteStream, make_mock_bot

from apimusicbot import DownloadError


async def test_download_completion_progress_and_verification(
    tmp_path: Path, sample_audio_bytes: bytes
) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "Content-Type": "audio/mp4",
                "Content-Length": str(len(sample_audio_bytes)),
            },
            content=sample_audio_bytes,
        )

    dest = tmp_path / "song.mp3"
    progress_events: list[tuple[int, int | None]] = []

    async def on_progress(written: int, total: int | None) -> None:
        progress_events.append((written, total))

    async with make_mock_bot(handler, chunk_size=2048) as music:
        res = await music.download("dQw4w9WgXcQ", dest, progress=on_progress)
        assert res.verified is True
        assert res.bytes_written == len(sample_audio_bytes)
        assert dest.exists()
        assert dest.read_bytes() == sample_audio_bytes
        assert not (tmp_path / "song.mp3.part").exists()
        assert progress_events[-1] == (len(sample_audio_bytes), len(sample_audio_bytes))

        # Second call without overwrite returns cached file without hitting network again
        res2 = await music.download("dQw4w9WgXcQ", dest, overwrite=False)
        assert res2.bytes_written == len(sample_audio_bytes)


async def test_download_incomplete_cleanup_and_cancellation(
    tmp_path: Path, sample_audio_bytes: bytes
) -> None:
    # 1. Server declares Content-Length=8195 but closes after 2048 bytes
    truncated_stream = TrackingAsyncByteStream([sample_audio_bytes[:2048]])

    def handler_truncated(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "Content-Type": "audio/mp4",
                "Content-Length": str(len(sample_audio_bytes)),
            },
            stream=truncated_stream,
        )

    dest = tmp_path / "incomplete.mp3"
    async with make_mock_bot(handler_truncated) as music:
        with pytest.raises(DownloadError, match="Incomplete download"):
            await music.download("dQw4w9WgXcQ", dest)
    assert not dest.exists()
    assert not (tmp_path / "incomplete.mp3.part").exists()

    # 2. Cancellation removes .part file
    slow_stream = TrackingAsyncByteStream([b"x" * 1024] * 10, delay=0.05)

    def handler_slow(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "audio/mp4"}, stream=slow_stream)

    dest_cancel = tmp_path / "cancel.mp3"
    async with make_mock_bot(handler_slow) as music:
        task = asyncio.create_task(music.download("dQw4w9WgXcQ", dest_cancel))
        await asyncio.sleep(0.08)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert not dest_cancel.exists()
    assert not (tmp_path / "cancel.mp3.part").exists()


async def test_download_resume_with_range_and_fallback_when_ignored(
    tmp_path: Path, sample_audio_bytes: bytes
) -> None:
    dest = tmp_path / "resumed.mp3"
    part = tmp_path / "resumed.mp3.part"
    part.write_bytes(sample_audio_bytes[:3000])

    # Server honors Range -> 206 Partial Content
    def handler_206(req: httpx.Request) -> httpx.Response:
        assert req.headers.get("Range") == "bytes=3000-"
        rem = sample_audio_bytes[3000:]
        total_len = len(sample_audio_bytes)
        return httpx.Response(
            206,
            headers={
                "Content-Type": "audio/mp4",
                "Content-Length": str(len(rem)),
                "Content-Range": f"bytes 3000-{total_len - 1}/{total_len}",
                "Accept-Ranges": "bytes",
            },
            content=rem,
        )

    async with make_mock_bot(handler_206) as music:
        res = await music.download("dQw4w9WgXcQ", dest, resume=True)
        assert res.resumed is True
        assert dest.read_bytes() == sample_audio_bytes

    # If server ignores Range and sends 200 OK, must restart cleanly instead of appending
    dest2 = tmp_path / "restart.mp3"
    part2 = tmp_path / "restart.mp3.part"
    part2.write_bytes(b"STALE_PREFIX")

    def handler_200(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "audio/mp4", "Content-Length": str(len(sample_audio_bytes))},
            content=sample_audio_bytes,
        )

    async with make_mock_bot(handler_200) as music:
        res2 = await music.download("dQw4w9WgXcQ", dest2, resume=True)
        assert res2.resumed is False
        assert dest2.read_bytes() == sample_audio_bytes

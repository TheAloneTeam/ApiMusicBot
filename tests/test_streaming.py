"""Tests for chunked streaming, Range requests, cancellation, and stream cleanup."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from tests.conftest import TrackingAsyncByteStream, make_mock_bot

from apimusicbot import StreamError


async def test_chunked_streaming_incremental_consumption(sample_audio_bytes: bytes) -> None:
    chunks_in = [sample_audio_bytes[i : i + 1024] for i in range(0, len(sample_audio_bytes), 1024)]
    byte_stream = TrackingAsyncByteStream(chunks_in)

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/downloads/test_api_key_123456/dQw4w9WgXcQ.mp3"
        return httpx.Response(
            200,
            headers={
                "Content-Type": "audio/mp4",
                "Content-Length": str(len(sample_audio_bytes)),
                "Accept-Ranges": "bytes",
            },
            stream=byte_stream,
        )

    async with make_mock_bot(handler, chunk_size=1024) as music:
        collected = bytearray()
        async with await music.get_stream("dQw4w9WgXcQ") as stream:
            assert stream.status_code == 200
            assert stream.accepts_ranges is True
            assert stream.total_size == len(sample_audio_bytes)
            async for chunk in stream.iter_chunks():
                collected.extend(chunk)
        assert bytes(collected) == sample_audio_bytes
        assert stream.bytes_read == len(sample_audio_bytes)
    assert byte_stream.closed is True


async def test_range_request_and_partial_response(sample_audio_bytes: bytes) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        range_hdr = req.headers.get("Range")
        assert range_hdr == "bytes=100-199"
        sliced = sample_audio_bytes[100:200]
        return httpx.Response(
            206,
            headers={
                "Content-Type": "audio/mp4",
                "Content-Length": str(len(sliced)),
                "Content-Range": f"bytes 100-199/{len(sample_audio_bytes)}",
                "Accept-Ranges": "bytes",
            },
            content=sliced,
        )

    async with make_mock_bot(handler) as music:
        async with await music.get_stream("dQw4w9WgXcQ", range_start=100, range_end=199) as stream:
            assert stream.is_partial is True
            assert stream.total_size == len(sample_audio_bytes)
            data = b"".join([c async for c in stream.iter_chunks()])
            assert data == sample_audio_bytes[100:200]


async def test_stream_cancellation_closes_response() -> None:
    byte_stream = TrackingAsyncByteStream([b"a" * 1024] * 10, delay=0.05)

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "audio/mpeg"}, stream=byte_stream)

    async with make_mock_bot(handler) as music:

        async def _consume() -> None:
            async with await music.get_stream("dQw4w9WgXcQ") as stream:
                async for _ in stream.iter_chunks():
                    pass

        task = asyncio.create_task(_consume())
        await asyncio.sleep(0.08)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert byte_stream.closed is True


async def test_stream_interruption_and_json_rejection() -> None:
    broken_stream = TrackingAsyncByteStream([b"part1", b"part2"], fail_after=1)

    def handler_broken(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "audio/mpeg"}, stream=broken_stream)

    async with make_mock_bot(handler_broken) as music:
        async with await music.get_stream("dQw4w9WgXcQ") as stream:
            with pytest.raises(StreamError, match="interrupted"):
                async for _ in stream.iter_chunks():
                    pass
    assert broken_stream.closed is True

    def handler_json(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "prefetching"})

    async with make_mock_bot(handler_json) as music:
        with pytest.raises(StreamError, match="JSON"):
            await music.get_stream("dQw4w9WgXcQ")

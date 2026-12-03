"""Shared fixtures and deterministic mock HTTP transports for tests."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from apimusicbot import Config, MusicBot


class TrackingAsyncByteStream(httpx.AsyncByteStream):
    def __init__(
        self, chunks: list[bytes], *, fail_after: int | None = None, delay: float = 0.0
    ) -> None:
        self._chunks = chunks
        self._fail_after = fail_after
        self._delay = delay
        self.closed = False

    async def __aiter__(self):
        for idx, chunk in enumerate(self._chunks):
            if self._delay:
                await asyncio.sleep(self._delay)
            if self._fail_after is not None and idx >= self._fail_after:
                raise httpx.ReadError("simulated socket reset")
            yield chunk

    async def aclose(self) -> None:
        self.closed = True


def make_mock_bot(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    api_url: str = "https://www.riteshyt.in",
    api_key: str = "test_api_key_123456",
    **config_kwargs: Any,
) -> MusicBot:
    transport = httpx.MockTransport(handler)
    client = httpx.AsyncClient(transport=transport, follow_redirects=True)
    cfg = Config(
        api_url=api_url,
        api_key=api_key,
        retry_base_delay=0.01,
        retry_max_delay=0.02,
        **config_kwargs,
    )
    return MusicBot(config=cfg, http_client=client)


@pytest.fixture
def sample_audio_bytes() -> bytes:
    return b"ID3" + b"\x00\x01\x02\x03" * 2048  # 8195 bytes

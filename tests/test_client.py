"""Tests for package imports, configuration, client lifecycle, and cache behavior."""

from __future__ import annotations

import asyncio

import httpx
import pytest

import apimusicbot
from apimusicbot import (
    DEFAULT_API_KEY,
    DEFAULT_API_URL,
    AppleMusic,
    Config,
    Instagram,
    MusicBot,
    SoundCloud,
    Spotify,
    Telegram,
    TTLCache,
    YouTube,
)


def test_public_imports() -> None:
    assert apimusicbot.__version__ == "0.1.0"
    assert MusicBot is not None
    assert YouTube is not None
    assert Spotify is not None
    assert AppleMusic is not None
    assert Instagram is not None
    assert Telegram is not None
    assert SoundCloud is not None


def test_default_config_and_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "APIMUSICBOT_API_URL",
        "API_URL",
        "ALONE_API_URL",
        "RITESH_API_URL",
        "APIMUSICBOT_API_KEY",
        "API_KEY",
        "ALONE_API_KEY",
        "RITESH_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)

    cfg = Config()
    assert cfg.api_url == DEFAULT_API_URL
    assert cfg.api_key == DEFAULT_API_KEY
    assert cfg.masked_api_key().startswith("rite")
    assert cfg.masked_api_key().endswith("fce7")
    assert DEFAULT_API_KEY not in cfg.masked_api_key()

    monkeypatch.setenv("APIMUSICBOT_API_URL", "https://api.riteshyt.in/")
    monkeypatch.setenv("APIMUSICBOT_API_KEY", "custom_secret_key_999")
    cfg2 = Config()
    assert cfg2.api_url == "https://api.riteshyt.in"
    assert cfg2.api_key == "custom_secret_key_999"


async def test_client_context_manager_and_cleanup() -> None:
    async with MusicBot() as music:
        client = await music.transport.get_client()
        assert not client.is_closed
        assert "youtube" in music.supported_platforms()
        assert "spotify" in music.supported_platforms()
        assert "applemusic" in music.supported_platforms()
        assert "instagram" in music.supported_platforms()
        assert "telegram" in music.supported_platforms()
        assert "soundcloud" in music.supported_platforms()
    assert client.is_closed


async def test_standalone_platform_cleanup() -> None:
    async with YouTube() as yt:
        c = await yt.transport.get_client()
        assert not c.is_closed
    assert c.is_closed


async def test_cache_ttl_lru_and_invalidation() -> None:
    cache: TTLCache[str] = TTLCache(max_size=2, ttl_seconds=0.08)
    await cache.set("k1", "v1")
    await cache.set("k2", "v2")
    assert await cache.get("k1") == "v1"  # promotes k1, k2 is LRU
    await cache.set("k3", "v3")
    assert await cache.get("k2") is None  # evicted by LRU
    assert await cache.get("k1") == "v1"
    await asyncio.sleep(0.1)
    assert await cache.get("k1") is None  # expired
    await cache.set("k4", "v4")
    assert await cache.invalidate("k4") is True
    assert await cache.invalidate("k4") is False


async def test_api_key_sent_and_cached_search() -> None:
    calls: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return httpx.Response(
            200,
            json={
                "result": [
                    {
                        "id": "dQw4w9WgXcQ",
                        "title": "Never Gonna Give You Up",
                        "duration": "3:34",
                        "thumbnails": [
                            {"url": "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg?x=1"}
                        ],
                    }
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    http_client = httpx.AsyncClient(transport=transport)
    cfg = Config(api_key="my_test_key_abc", cache_enabled=True, cache_ttl=60.0)
    async with MusicBot(config=cfg, http_client=http_client) as music:
        res1 = await music.search("rick astley")
        res2 = await music.search("rick astley")
        assert len(res1) == 1
        assert res1[0].id == "dQw4w9WgXcQ"
        assert res1[0].thumbnail == "https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg"
        assert res1 == res2
        assert len(calls) == 1  # second call served from TTLCache
        assert calls[0].url.params["api_key"] == "my_test_key_abc"
        await music.clear_cache()
        await music.search("rick astley")
        assert len(calls) == 2
    await http_client.aclose()

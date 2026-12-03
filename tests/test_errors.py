"""Tests for error handling, retries, HTTP 429, timeouts, malformed JSON, and secret redaction."""

from __future__ import annotations

import httpx
import pytest
from tests.conftest import make_mock_bot

from apimusicbot import (
    APIError,
    AuthenticationError,
    NotFoundError,
    RateLimitError,
    redact_secrets,
)


def test_secret_redaction() -> None:
    secret = "riteshpermanent_supersecret123"
    raw = f"GET https://www.riteshyt.in/downloads/{secret}/abc.mp3?api_key={secret} Bearer {secret}"
    redacted = redact_secrets(raw, (secret,))
    assert secret not in redacted
    assert "***REDACTED***" in redacted


async def test_authentication_and_not_found_errors_redact_keys() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/details":
            return httpx.Response(401, json={"detail": "Invalid API key: test_api_key_123456"})
        return httpx.Response(404, json={"detail": "Media not found."})

    async with make_mock_bot(handler) as music:
        with pytest.raises(AuthenticationError) as exc_info:
            await music.get_details("dQw4w9WgXcQ")
        assert "test_api_key_123456" not in str(exc_info.value)

        with pytest.raises(NotFoundError):
            await music.get_stream("dQw4w9WgXcQ")


async def test_rate_limit_retries_then_succeeds_or_raises() -> None:
    attempts = 0

    def handler_recover(req: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(
                429, headers={"Retry-After": "0.01"}, json={"detail": "Too many requests"}
            )
        return httpx.Response(
            200, json={"result": [{"id": "dQw4w9WgXcQ", "title": "Recovered", "duration": "3:34"}]}
        )

    async with make_mock_bot(handler_recover, max_retries=3) as music:
        res = await music.search("rick")
        assert len(res) == 1
        assert res[0].title == "Recovered"
        assert attempts == 3

    def handler_always_429(req: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "2"}, json={"detail": "Slow down"})

    async with make_mock_bot(handler_always_429, max_retries=1) as music:
        with pytest.raises(RateLimitError) as exc:
            await music.search("rick")
        assert exc.value.status_code == 429
        assert exc.value.retry_after == 2.0


async def test_timeout_and_malformed_responses() -> None:
    def handler_timeout(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=req)

    async with make_mock_bot(handler_timeout, max_retries=1) as music:
        with pytest.raises(APIError, match="failed"):
            await music.search("timeout test")

    def handler_bad_json(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, content=b"<html>not json</html>", headers={"Content-Type": "text/html"}
        )

    async with make_mock_bot(handler_bad_json) as music:
        with pytest.raises(APIError, match="Malformed JSON"):
            await music.search("bad json")

    def handler_wrong_type(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"result": "should_be_a_list"})

    async with make_mock_bot(handler_wrong_type) as music:
        with pytest.raises(APIError, match="must be a list"):
            await music.search("wrong type")

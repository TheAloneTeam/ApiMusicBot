"""Async HTTP transport with connection pooling, bounded concurrency, and safe retries."""

from __future__ import annotations

import asyncio
import email.utils
import logging
import random
import time
from typing import Any

import httpx

from .config import Config
from .exceptions import (
    APIError,
    AuthenticationError,
    NotFoundError,
    RateLimitError,
    redact_secrets,
)

logger = logging.getLogger("apimusicbot.transport")


def _parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    text = value.strip()
    try:
        return max(0.0, float(text))
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(text)
        return max(0.0, dt.timestamp() - time.time())
    except (TypeError, ValueError):
        return None


def _extract_error_detail(response: httpx.Response, secrets: tuple[str, ...]) -> str:
    try:
        data = response.json()
        if isinstance(data, dict):
            detail = data.get("detail") or data.get("error") or data.get("message")
            if detail:
                return redact_secrets(str(detail), secrets)
    except Exception:
        pass
    text = response.text.strip()
    if text:
        return redact_secrets(text[:300], secrets)
    return f"HTTP {response.status_code}"


class AsyncTransport:
    """Shared async HTTP transport wrapping ``httpx.AsyncClient``."""

    def __init__(
        self,
        config: Config,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.config = config
        self._external_client = http_client is not None
        self._client = http_client
        self._semaphore = asyncio.Semaphore(config.max_concurrency)
        self._closed = False

    @property
    def _secrets(self) -> tuple[str, ...]:
        secrets = [self.config.api_key]
        if self.config.spotify_client_secret:
            secrets.append(self.config.spotify_client_secret)
        return tuple(s for s in secrets if s)

    def redact(self, text: str) -> str:
        return redact_secrets(text, self._secrets)

    def build_params(
        self, extra: dict[str, Any] | None = None, *, include_key: bool = True
    ) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if include_key and self.config.api_key:
            params["api_key"] = self.config.api_key
        if extra:
            for k, v in extra.items():
                if v is not None:
                    params[k] = v
        return params

    def build_url(self, path_or_url: str) -> str:
        if path_or_url.startswith(("http://", "https://")):
            return path_or_url
        if not path_or_url.startswith("/"):
            path_or_url = f"/{path_or_url}"
        return f"{self.config.api_url}{path_or_url}"

    async def get_client(self) -> httpx.AsyncClient:
        if self._closed:
            raise APIError("Transport client has been closed.")
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(
                    timeout=self.config.read_timeout,
                    connect=self.config.connect_timeout,
                ),
                limits=httpx.Limits(
                    max_connections=self.config.max_connections,
                    max_keepalive_connections=self.config.max_keepalive_connections,
                ),
                follow_redirects=True,
                headers={"User-Agent": self.config.user_agent},
            )
            self._external_client = False
        return self._client

    def _compute_backoff(self, attempt: int, retry_after: float | None = None) -> float:
        if retry_after is not None:
            return min(max(retry_after, 0.0), self.config.retry_max_delay * 3)
        exp = self.config.retry_base_delay * (2**attempt)
        jitter = random.uniform(0.0, self.config.retry_base_delay * 0.5)
        return float(min(exp + jitter, self.config.retry_max_delay))

    def _raise_for_status(self, response: httpx.Response, endpoint: str) -> None:
        status = response.status_code
        if 200 <= status < 300:
            return
        detail = _extract_error_detail(response, self._secrets)
        if status in (401, 403):
            raise AuthenticationError(
                f"Authentication failed ({status}): {detail}",
                status_code=status,
                endpoint=endpoint,
            )
        if status == 404:
            raise NotFoundError(
                f"Resource not found (404): {detail}",
                status_code=status,
                endpoint=endpoint,
            )
        if status == 429:
            retry_after = _parse_retry_after(response.headers.get("Retry-After"))
            raise RateLimitError(
                f"Rate limit exceeded (429): {detail}",
                retry_after=retry_after,
                status_code=status,
                endpoint=endpoint,
            )
        raise APIError(
            f"API error ({status}): {detail}",
            status_code=status,
            endpoint=endpoint,
        )

    async def request(
        self,
        method: str,
        path_or_url: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
        retry_safe: bool | None = None,
    ) -> httpx.Response:
        """Perform an HTTP request with concurrency limiting and safe retries."""
        url = self.build_url(path_or_url)
        endpoint = path_or_url.split("?")[0]
        is_safe = (
            (method.upper() in {"GET", "HEAD", "OPTIONS"}) if retry_safe is None else retry_safe
        )
        max_attempts = (self.config.max_retries + 1) if is_safe else 1

        last_exc: Exception | None = None
        for attempt in range(max_attempts):
            try:
                async with self._semaphore:
                    client = await self.get_client()
                    response = await client.request(
                        method,
                        url,
                        params=params,
                        json=json_body,
                        headers=headers,
                        timeout=timeout if timeout is not None else self.config.read_timeout,
                    )
                if response.status_code == 429:
                    retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                    if attempt + 1 < max_attempts:
                        delay = self._compute_backoff(attempt, retry_after)
                        logger.warning(
                            "HTTP 429 on %s; retrying in %.2fs (attempt %d/%d)",
                            self.redact(endpoint),
                            delay,
                            attempt + 1,
                            max_attempts,
                        )
                        await asyncio.sleep(delay)
                        continue
                    self._raise_for_status(response, endpoint)
                if response.status_code >= 500 and attempt + 1 < max_attempts:
                    delay = self._compute_backoff(attempt)
                    logger.warning(
                        "HTTP %d on %s; retrying in %.2fs (attempt %d/%d)",
                        response.status_code,
                        self.redact(endpoint),
                        delay,
                        attempt + 1,
                        max_attempts,
                    )
                    await asyncio.sleep(delay)
                    continue
                self._raise_for_status(response, endpoint)
                return response
            except asyncio.CancelledError:
                raise
            except (AuthenticationError, NotFoundError, RateLimitError, APIError):
                raise
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                if attempt + 1 < max_attempts:
                    delay = self._compute_backoff(attempt)
                    logger.warning(
                        "Transport error on %s (%s); retrying in %.2fs",
                        self.redact(endpoint),
                        self.redact(type(exc).__name__),
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise APIError(
                    f"Request to {self.redact(endpoint)} failed: {self.redact(str(exc))}",
                    endpoint=endpoint,
                ) from exc

        raise APIError(
            f"Request to {self.redact(endpoint)} failed: {self.redact(str(last_exc))}",
            endpoint=endpoint,
        )

    async def get_json(
        self,
        path_or_url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Perform a GET request and validate that the JSON body is a mapping."""
        response = await self.request(
            "GET",
            path_or_url,
            params=params,
            headers=headers,
            timeout=timeout,
        )
        try:
            payload = response.json()
        except ValueError as exc:
            raise APIError(
                f"Malformed JSON response from {self.redact(path_or_url)}",
                status_code=response.status_code,
                endpoint=path_or_url,
            ) from exc
        if not isinstance(payload, dict):
            raise APIError(
                f"Expected JSON object from {self.redact(path_or_url)}, "
                f"got {type(payload).__name__}",
                status_code=response.status_code,
                endpoint=path_or_url,
            )
        return payload

    async def post_json(
        self,
        path_or_url: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
        retry_safe: bool = False,
    ) -> dict[str, Any]:
        """Perform a POST request and validate that the JSON body is a mapping."""
        response = await self.request(
            "POST",
            path_or_url,
            params=params,
            json_body=json_body,
            headers=headers,
            timeout=timeout,
            retry_safe=retry_safe,
        )
        try:
            payload = response.json()
        except ValueError as exc:
            raise APIError(
                f"Malformed JSON response from {self.redact(path_or_url)}",
                status_code=response.status_code,
                endpoint=path_or_url,
            ) from exc
        if not isinstance(payload, dict):
            raise APIError(
                f"Expected JSON object from {self.redact(path_or_url)}, "
                f"got {type(payload).__name__}",
                status_code=response.status_code,
                endpoint=path_or_url,
            )
        return payload

    async def open_stream(
        self,
        path_or_url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
    ) -> httpx.Response:
        """Open a streaming GET response. Caller is responsible for closing it."""
        url = self.build_url(path_or_url)
        endpoint = path_or_url.split("?")[0]
        max_attempts = self.config.max_retries + 1
        stream_timeout = timeout if timeout is not None else self.config.stream_timeout

        for attempt in range(max_attempts):
            response: httpx.Response | None = None
            try:
                client = await self.get_client()
                req = client.build_request(
                    "GET",
                    url,
                    params=params,
                    headers=headers,
                    timeout=stream_timeout,
                )
                response = await client.send(req, stream=True)
                if response.status_code == 429:
                    retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                    await response.aread()
                    await response.aclose()
                    if attempt + 1 < max_attempts:
                        await asyncio.sleep(self._compute_backoff(attempt, retry_after))
                        continue
                    self._raise_for_status(response, endpoint)
                if response.status_code >= 500 and attempt + 1 < max_attempts:
                    await response.aread()
                    await response.aclose()
                    await asyncio.sleep(self._compute_backoff(attempt))
                    continue
                if response.status_code >= 400:
                    await response.aread()
                    await response.aclose()
                    self._raise_for_status(response, endpoint)
                return response
            except asyncio.CancelledError:
                if response is not None:
                    await response.aclose()
                raise
            except (AuthenticationError, NotFoundError, RateLimitError, APIError):
                raise
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if response is not None:
                    await response.aclose()
                if attempt + 1 < max_attempts:
                    await asyncio.sleep(self._compute_backoff(attempt))
                    continue
                raise APIError(
                    f"Stream request to {self.redact(endpoint)} failed: {self.redact(str(exc))}",
                    endpoint=endpoint,
                ) from exc

        raise APIError(f"Failed to open stream for {self.redact(endpoint)}", endpoint=endpoint)

    async def aclose(self) -> None:
        self._closed = True
        if self._client is not None and not self._external_client and not self._client.is_closed:
            await self._client.aclose()
        self._client = None

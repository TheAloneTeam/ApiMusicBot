"""Chunked audio/video streaming and verified disk download primitives."""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx

from .exceptions import DownloadError, StreamError
from .models import DownloadResult
from .transport import AsyncTransport

ProgressCallback = Callable[[int, int | None], Awaitable[None] | None]

_CONTENT_RANGE_RE = re.compile(r"^bytes\s+(\d+)-(\d+)/(\d+|\*)$", re.IGNORECASE)


def parse_content_range(header_value: str | None) -> tuple[int, int, int | None] | None:
    """Parse ``Content-Range: bytes start-end/total`` header."""
    if not header_value:
        return None
    match = _CONTENT_RANGE_RE.match(header_value.strip())
    if not match:
        return None
    start = int(match.group(1))
    end = int(match.group(2))
    total_raw = match.group(3)
    total = None if total_raw == "*" else int(total_raw)
    return start, end, total


def _parse_int_header(value: str | None) -> int | None:
    if not value:
        return None
    try:
        parsed = int(value.strip())
        return parsed if parsed >= 0 else None
    except ValueError:
        return None


class AudioStream:
    """Async context manager for incremental, bounded-memory chunked streaming.

    Supports HTTP ``Range`` requests (partial ``206`` responses) and explicit cleanup
    upon exit, cancellation, or error.
    """

    def __init__(
        self,
        transport: AsyncTransport,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        chunk_size: int = 65536,
        platform: str = "youtube",
        identifier: str = "",
        media_type: str = "audio",
        range_start: int | None = None,
        range_end: int | None = None,
        timeout: float | None = None,
    ) -> None:
        self._transport = transport
        self._url = url
        self._params = params
        self._headers = dict(headers or {})
        self.chunk_size = chunk_size
        self.platform = platform
        self.identifier = identifier
        self.media_type = media_type
        self.range_start = range_start
        self.range_end = range_end
        self._timeout = timeout

        if range_start is not None or range_end is not None:
            if range_start is not None and range_start < 0:
                raise StreamError("range_start must be >= 0", platform=platform)
            if range_end is not None and range_start is not None and range_end < range_start:
                raise StreamError("range_end must be >= range_start", platform=platform)
            start_str = str(range_start or 0)
            end_str = "" if range_end is None else str(range_end)
            self._headers["Range"] = f"bytes={start_str}-{end_str}"

        self._response: httpx.Response | None = None
        self._closed = False
        self.bytes_read = 0
        self._status_code: int | None = None
        self._content_type: str | None = None
        self._content_length: int | None = None
        self._total_size: int | None = None
        self._accepts_ranges: bool = False

    async def open(self) -> AudioStream:
        """Open the underlying HTTP streaming response if not already open."""
        if self._response is not None:
            return self
        if self._closed:
            raise StreamError("Cannot reopen a closed AudioStream.", platform=self.platform)
        self._response = await self._transport.open_stream(
            self._url,
            params=self._params,
            headers=self._headers or None,
            timeout=self._timeout,
        )
        self._status_code = self._response.status_code
        raw_ct = self._response.headers.get("Content-Type")
        self._content_type = str(raw_ct) if raw_ct is not None else None
        self._content_length = _parse_int_header(self._response.headers.get("Content-Length"))
        cr = parse_content_range(self._response.headers.get("Content-Range"))
        if cr is not None and cr[2] is not None:
            self._total_size = cr[2]
        elif self._status_code == 200:
            self._total_size = self._content_length
        accept = self._response.headers.get("Accept-Ranges", "").lower()
        self._accepts_ranges = accept == "bytes" or self._status_code == 206

        content_type = self._content_type or ""
        if "application/json" in content_type.lower():
            # Server returned JSON (e.g., error or prefetch status) instead of media bytes
            raw = await self._response.aread()
            await self.aclose()
            snippet = self._transport.redact(raw.decode("utf-8", errors="replace")[:250])
            raise StreamError(
                f"Expected media stream but received JSON payload: {snippet}",
                platform=self.platform,
            )
        return self

    async def __aenter__(self) -> AudioStream:
        return await self.open()

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.aclose()

    @property
    def status_code(self) -> int | None:
        return self._status_code

    @property
    def is_partial(self) -> bool:
        return self._status_code == 206

    @property
    def content_type(self) -> str | None:
        return self._content_type

    @property
    def content_length(self) -> int | None:
        return self._content_length

    @property
    def total_size(self) -> int | None:
        """Total entity size in bytes (parsed from Content-Range when 206, else Content-Length)."""
        return self._total_size

    @property
    def accepts_ranges(self) -> bool:
        return self._accepts_ranges

    async def iter_chunks(self, chunk_size: int | None = None) -> AsyncIterator[bytes]:
        """Yield non-empty media byte chunks incrementally without buffering the whole stream."""
        if self._response is None:
            await self.open()
        assert self._response is not None
        size = chunk_size or self.chunk_size
        try:
            async for chunk in self._response.aiter_bytes(chunk_size=size):
                if chunk:
                    self.bytes_read += len(chunk)
                    yield chunk
        except asyncio.CancelledError:
            await self.aclose()
            raise
        except (httpx.TimeoutException, httpx.TransportError, httpx.StreamError) as exc:
            await self.aclose()
            raise StreamError(
                f"Stream interrupted after {self.bytes_read} bytes: "
                f"{self._transport.redact(str(exc))}",
                platform=self.platform,
            ) from exc

    async def aclose(self) -> None:
        self._closed = True
        if self._response is not None:
            with contextlib.suppress(Exception):
                await self._response.aclose()
            self._response = None


async def _invoke_progress(
    callback: ProgressCallback | None,
    written: int,
    total: int | None,
) -> None:
    if callback is None:
        return
    result = callback(written, total)
    if asyncio.iscoroutine(result) or isinstance(result, Awaitable):
        await result


def _append_chunk_sync(path: Path, data: bytes) -> None:
    with path.open("ab") as fh:
        fh.write(data)


def _write_new_sync(path: Path) -> None:
    with path.open("wb"):
        pass


def _stat_size_if_exists(path: Path) -> int | None:
    if path.exists():
        return path.stat().st_size
    return None


def _prepare_part_sync(dest_path: Path, part_path: Path, resume: bool) -> int:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if resume and part_path.exists():
        return part_path.stat().st_size
    part_path.unlink(missing_ok=True)
    return 0


def _finalize_part_sync(
    part_path: Path, dest_path: Path, expected_total: int | None, platform: str
) -> int:
    if not part_path.exists():
        raise DownloadError(
            "Temporary download file vanished before verification.", platform=platform
        )
    actual_size = part_path.stat().st_size
    if actual_size <= 0:
        raise DownloadError("Downloaded media file is empty (0 bytes).", platform=platform)
    if expected_total is not None and actual_size != expected_total:
        raise DownloadError(
            f"Incomplete download: expected {expected_total} bytes, got {actual_size} bytes.",
            platform=platform,
        )
    os.replace(part_path, dest_path)
    return actual_size


async def stream_to_file(
    transport: AsyncTransport,
    url: str,
    destination: str | Path,
    *,
    params: dict[str, Any] | None = None,
    chunk_size: int = 65536,
    platform: str = "youtube",
    identifier: str = "",
    media_type: str = "audio",
    overwrite: bool = False,
    resume: bool = False,
    progress: ProgressCallback | None = None,
    timeout: float | None = None,
) -> DownloadResult:
    """Stream media incrementally to ``destination`` via a ``.part`` temp file and verify."""
    dest_path = Path(destination)
    existing_dest_size = await asyncio.to_thread(_stat_size_if_exists, dest_path)
    if existing_dest_size is not None and not overwrite and existing_dest_size > 0:
        return DownloadResult(
            path=dest_path,
            bytes_written=existing_dest_size,
            total_bytes=existing_dest_size,
            platform=platform,
            identifier=identifier,
            media_type=media_type,
            verified=True,
        )

    part_path = dest_path.with_name(f"{dest_path.name}.part")
    existing_part_size = await asyncio.to_thread(_prepare_part_sync, dest_path, part_path, resume)

    range_start = existing_part_size if (resume and existing_part_size > 0) else None
    stream = AudioStream(
        transport,
        url,
        params=params,
        chunk_size=chunk_size,
        platform=platform,
        identifier=identifier,
        media_type=media_type,
        range_start=range_start,
        timeout=timeout,
    )

    resumed_active = False
    written = 0
    expected_total: int | None = None
    content_type: str | None = None

    try:
        async with stream:
            content_type = stream.content_type
            if range_start is not None and stream.is_partial:
                resumed_active = True
                written = existing_part_size
                expected_total = stream.total_size
            else:
                # Either fresh download or server ignored Range and sent 200 OK -> truncate
                await asyncio.to_thread(_write_new_sync, part_path)
                written = 0
                expected_total = stream.total_size or stream.content_length

            await _invoke_progress(progress, written, expected_total)

            async for chunk in stream.iter_chunks(chunk_size=chunk_size):
                await asyncio.to_thread(_append_chunk_sync, part_path, chunk)
                written += len(chunk)
                await _invoke_progress(progress, written, expected_total)

        actual_size = await asyncio.to_thread(
            _finalize_part_sync, part_path, dest_path, expected_total, platform
        )
        return DownloadResult(
            path=dest_path,
            bytes_written=actual_size,
            total_bytes=expected_total if expected_total is not None else actual_size,
            platform=platform,
            identifier=identifier,
            media_type=media_type,
            content_type=content_type,
            resumed=resumed_active,
            verified=True,
        )
    except asyncio.CancelledError:
        part_path.unlink(missing_ok=True)
        raise
    except StreamError as exc:
        if not resume:
            part_path.unlink(missing_ok=True)
        raise DownloadError(str(exc), platform=platform) from exc
    except DownloadError:
        if not resume:
            part_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        if not resume:
            part_path.unlink(missing_ok=True)
        raise DownloadError(
            f"Download failed for {identifier or url}: {transport.redact(str(exc))}",
            platform=platform,
        ) from exc

"""Telegram link parser and optional authenticated Pyrogram/Pyrofork media adapter.

Important distinction:
    * **Telegram-backed song cache** (already indexed YouTube tracks) is
      accessed transparently through the AloneMusic HTTP API (``/downloads/...``
      and ``/download``) without requiring any Telegram credentials.
    * **Direct Telegram message links** (``https://t.me/<channel>/<msg_id>``)
      require an authenticated Pyrogram/Pyrofork client supplied by the caller.
      This package never bundles bot tokens, session strings, or MongoDB URIs.
"""

from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path
from typing import Any

from ..exceptions import AuthenticationError, DownloadError, NotFoundError, ValidationError
from ..models import DownloadResult, PlatformCapabilities, Track, format_duration
from ..streaming import ProgressCallback, _invoke_progress
from .base import BasePlatform, require_non_empty

_TG_PUBLIC_RE = re.compile(
    r"^(?:https?://)?(?:t\.me|telegram\.me)/([a-zA-Z0-9_]{3,})/(\d+)(?:\?.*)?$",
    re.IGNORECASE,
)
_TG_PRIVATE_RE = re.compile(
    r"^(?:https?://)?(?:t\.me|telegram\.me)/c/(\d+)/(\d+)(?:\?.*)?$",
    re.IGNORECASE,
)


def parse_telegram_link(url: str) -> tuple[str | int, int]:
    """Parse a Telegram message link into ``(chat_identifier, message_id)``."""
    text = require_non_empty(url, "url")
    priv = _TG_PRIVATE_RE.match(text)
    if priv:
        chat_id = int(f"-100{priv.group(1)}")
        msg_id = int(priv.group(2))
        return chat_id, msg_id
    pub = _TG_PUBLIC_RE.match(text)
    if pub:
        username = pub.group(1)
        if username.lower() in ("c", "joinchat", "addstickers", "s"):
            raise ValidationError(f"Unsupported Telegram link format: {url}")
        return username, int(pub.group(2))
    raise ValidationError(f"Invalid Telegram message URL: {url}")


class TelegramClient(BasePlatform):
    """Telegram direct message resolver and optional Pyrogram/Pyrofork downloader."""

    name = "telegram"
    url_patterns = (re.compile(r"(?:https?://)?(?:t\.me|telegram\.me)/", re.IGNORECASE),)
    capabilities = PlatformCapabilities(
        platform="telegram",
        search=False,
        details=True,
        playlist=False,
        formats=False,
        stream=False,
        download=True,
        resolve_url=True,
        prefetch=False,
        requires_auth=True,
        direct_media_available=False,
        notes=(
            "Direct Telegram message links require a caller-supplied authenticated "
            "Pyrogram/Pyrofork client (optional dependency `apimusicbot[telegram]`). "
            "API-indexed songs use the AloneMusic HTTP API directly."
        ),
    )

    def __init__(
        self,
        transport=None,
        config=None,
        cache=None,
        *,
        telegram_client: Any = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(transport, config, cache, **kwargs)
        self._telegram_client = telegram_client

    async def resolve_url(self, url: str, **options: Any) -> Track:
        chat, msg_id = parse_telegram_link(url)
        return Track(
            id=f"{chat}:{msg_id}",
            title=f"Telegram Message {msg_id}",
            platform=self.name,
            url=url,
            is_direct_streamable=False,
            extra={"chat": chat, "message_id": msg_id},
        )

    async def get_details(self, identifier: str, **options: Any) -> Track:
        tg_client = options.get("telegram_client") or self._telegram_client
        chat, msg_id = parse_telegram_link(identifier)
        if tg_client is None:
            return await self.resolve_url(identifier)

        msg = await tg_client.get_messages(chat, msg_id)
        if msg is None or getattr(msg, "empty", False):
            raise NotFoundError(
                f"Telegram message not found: {identifier}", status_code=404, platform=self.name
            )

        media = (
            getattr(msg, "audio", None)
            or getattr(msg, "voice", None)
            or getattr(msg, "video", None)
            or getattr(msg, "document", None)
        )
        if media is None:
            raise NotFoundError(
                f"Telegram message {msg_id} contains no downloadable media.",
                status_code=404,
                platform=self.name,
            )

        dur = getattr(media, "duration", None)
        title = (
            getattr(media, "title", None)
            or getattr(media, "file_name", None)
            or f"Telegram Media {msg_id}"
        )
        artist = getattr(media, "performer", None)
        media_type = "video" if getattr(msg, "video", None) else "audio"
        return Track(
            id=getattr(media, "file_unique_id", f"{chat}:{msg_id}"),
            title=str(title),
            platform=self.name,
            url=identifier,
            artist=artist,
            duration_seconds=int(dur) if dur is not None else None,
            duration_text=format_duration(dur),
            media_type=media_type,
            is_direct_streamable=False,
            extra={
                "chat": chat,
                "message_id": msg_id,
                "file_size": getattr(media, "file_size", None),
                "file_name": getattr(media, "file_name", None),
            },
        )

    async def download(
        self,
        identifier: str,
        destination: str | Path | None = None,
        *,
        progress: ProgressCallback | None = None,
        telegram_client: Any = None,
        overwrite: bool = False,
        **options: Any,
    ) -> DownloadResult:
        tg_client = telegram_client or self._telegram_client
        if tg_client is None:
            raise AuthenticationError(
                "Direct Telegram message downloads require an authenticated Pyrogram/Pyrofork "
                "client passed via `telegram_client=...`. No bot tokens or session strings are "
                "bundled in apimusicbot.",
                status_code=401,
                platform=self.name,
            )

        chat, msg_id = parse_telegram_link(identifier)
        msg = await tg_client.get_messages(chat, msg_id)
        if msg is None or getattr(msg, "empty", False):
            raise NotFoundError(
                f"Telegram message not found: {identifier}", status_code=404, platform=self.name
            )

        media = (
            getattr(msg, "audio", None)
            or getattr(msg, "voice", None)
            or getattr(msg, "video", None)
            or getattr(msg, "document", None)
        )
        if media is None:
            raise NotFoundError(
                f"Telegram message {msg_id} contains no downloadable media.",
                status_code=404,
                platform=self.name,
            )

        ext = "mp4" if getattr(msg, "video", None) else "ogg"
        file_name = getattr(media, "file_name", None)
        if file_name and "." in file_name:
            ext = file_name.rsplit(".", 1)[-1]
        unique_id = getattr(media, "file_unique_id", f"{chat}_{msg_id}")
        dest = (
            Path(destination)
            if destination is not None
            else Path("downloads") / f"{unique_id}.{ext}"
        )

        def _existing_size() -> int | None:
            if dest.exists():
                return dest.stat().st_size
            return None

        existing_size = await asyncio.to_thread(_existing_size)
        if existing_size is not None and not overwrite and existing_size > 0:
            return DownloadResult(
                path=dest,
                bytes_written=existing_size,
                total_bytes=existing_size,
                platform=self.name,
                identifier=str(unique_id),
                media_type="video" if getattr(msg, "video", None) else "audio",
                verified=True,
            )

        await asyncio.to_thread(dest.parent.mkdir, parents=True, exist_ok=True)
        part_path = dest.with_name(f"{dest.name}.part")

        async def _tg_progress(current: int, total: int) -> None:
            await _invoke_progress(progress, current, total or None)

        def _finalize_tg(saved_file: str | None) -> int:
            if not saved_file:
                raise DownloadError(
                    "Telegram download_media did not produce a file.", platform=self.name
                )
            saved_path = Path(saved_file)
            if not saved_path.exists():
                raise DownloadError(
                    "Telegram download_media did not produce a file.", platform=self.name
                )
            actual_size = saved_path.stat().st_size
            if actual_size <= 0:
                raise DownloadError("Downloaded Telegram media is empty.", platform=self.name)
            os.replace(saved_path, dest)
            return actual_size

        try:
            saved = await tg_client.download_media(
                msg,
                file_name=str(part_path),
                progress=_tg_progress if progress else None,
            )
            actual_size = await asyncio.to_thread(_finalize_tg, saved)
            return DownloadResult(
                path=dest,
                bytes_written=actual_size,
                total_bytes=getattr(media, "file_size", None) or actual_size,
                platform=self.name,
                identifier=str(unique_id),
                media_type="video" if getattr(msg, "video", None) else "audio",
                verified=True,
            )
        except Exception as exc:
            part_path.unlink(missing_ok=True)
            if isinstance(exc, DownloadError):
                raise
            raise DownloadError(
                f"Telegram media download failed: {exc}", platform=self.name
            ) from exc

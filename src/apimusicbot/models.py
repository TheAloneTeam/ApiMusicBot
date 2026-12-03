"""Consistent metadata and result models for apimusicbot."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


def parse_duration_seconds(duration: str | int | float | None) -> int | None:
    """Parse ``HH:MM:SS``, ``MM:SS``, or numeric duration into integer seconds."""
    if duration is None or duration == "" or str(duration).lower() == "none":
        return None
    if isinstance(duration, (int, float)):
        return max(0, int(duration))
    text = str(duration).strip()
    if text.isdigit():
        return int(text)
    parts = text.split(":")
    try:
        nums = [int(p) for p in parts]
    except ValueError:
        return None
    if len(nums) == 3:
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    if len(nums) == 1:
        return nums[0]
    return None


def format_duration(seconds: int | float | None) -> str | None:
    """Format integer seconds into ``MM:SS`` or ``H:MM:SS``."""
    if seconds is None:
        return None
    total = max(0, int(seconds))
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


@dataclass(slots=True, frozen=True)
class PlatformCapabilities:
    """Explicit declaration of operations supported by a platform adapter."""

    platform: str
    search: bool = False
    details: bool = False
    playlist: bool = False
    formats: bool = False
    stream: bool = False
    download: bool = False
    resolve_url: bool = False
    prefetch: bool = False
    requires_auth: bool = False
    direct_media_available: bool = False
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class MediaFormat:
    """Represents a downloadable or streamable media format/variant."""

    format_id: str
    ext: str | None = None
    quality: str | None = None
    media_type: str = "audio"
    url: str | None = None
    direct_url: str | None = None
    bitrate: int | None = None
    filesize: int | None = None
    width: int | None = None
    height: int | None = None
    has_audio: bool | None = None
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class Track:
    """Unified track/media metadata model returned across platforms."""

    id: str
    title: str
    platform: str
    url: str | None = None
    artist: str | None = None
    album: str | None = None
    duration_seconds: int | None = None
    duration_text: str | None = None
    thumbnail: str | None = None
    media_type: str = "audio"
    stream_url: str | None = None
    preview_url: str | None = None
    formats: list[MediaFormat] = field(default_factory=list)
    cached_on_server: bool | None = None
    is_direct_streamable: bool = False
    source_query: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        dur = f" [{self.duration_text}]" if self.duration_text else ""
        artist = f" - {self.artist}" if self.artist else ""
        return f"{self.title}{artist}{dur} ({self.platform}:{self.id})"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["formats"] = [f.to_dict() for f in self.formats]
        return data


@dataclass(slots=True)
class SearchResult:
    """Single item returned by a search query."""

    id: str
    title: str
    platform: str
    url: str | None = None
    duration_seconds: int | None = None
    duration_text: str | None = None
    thumbnail: str | None = None
    published_time: str | None = None
    views_text: str | None = None
    channel: str | None = None

    def __str__(self) -> str:
        dur = f" [{self.duration_text}]" if self.duration_text else ""
        return f"{self.title}{dur} ({self.platform}:{self.id})"

    def to_track(self) -> Track:
        return Track(
            id=self.id,
            title=self.title,
            platform=self.platform,
            url=self.url,
            artist=self.channel,
            duration_seconds=self.duration_seconds,
            duration_text=self.duration_text,
            thumbnail=self.thumbnail,
            is_direct_streamable=(self.platform == "youtube"),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class Playlist:
    """Playlist, album, or artist collection metadata and tracks."""

    id: str
    platform: str
    url: str | None = None
    title: str | None = None
    tracks: list[Track] = field(default_factory=list)
    track_queries: list[str] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.tracks) or len(self.track_queries)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "platform": self.platform,
            "url": self.url,
            "title": self.title,
            "tracks": [t.to_dict() for t in self.tracks],
            "track_queries": list(self.track_queries),
        }


@dataclass(slots=True)
class DownloadResult:
    """Result of downloading media to disk."""

    path: Path
    bytes_written: int
    total_bytes: int | None
    platform: str
    identifier: str
    media_type: str
    content_type: str | None = None
    resumed: bool = False
    verified: bool = True

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["path"] = str(self.path)
        return data


@dataclass(slots=True)
class LyricsResult:
    """Synchronized or plain lyrics retrieved from ``/api/lyrics``."""

    title: str
    artist: str | None = None
    synced_lyrics: str | None = None
    plain_lyrics: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

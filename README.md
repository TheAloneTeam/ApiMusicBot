# APIMusicBot

**`apimusicbot`** is a standalone, asynchronous Python library for multi-platform music search, metadata retrieval, chunked audio streaming, and verified media downloads, built around the [TheAloneTeam/AloneMusic](https://github.com/TheAloneTeam/AloneMusic) platform integrations and API (`https://www.riteshyt.in`).

## Features

- **Zero-config default setup**: Uses the existing AloneMusic API (`https://www.riteshyt.in`) out of the box—no manual backend rebuild or database duplication required.
- **Explicit multi-platform capability model**: Supports YouTube, Spotify, Apple Music, Instagram, Telegram, SoundCloud, plus 29 additional `AllSupport` platforms, without faking downloads where only metadata exists.
- **Incremental chunked streaming**: `AudioStream` consumes audio chunk-by-chunk with bounded memory, HTTP `Range` (`206 Partial Content`) support, cancellation cleanup, and connection pooling via `httpx.AsyncClient`.
- **Verified disk downloads**: Streams via `.part` temporary files, verifies `Content-Length` / `Content-Range` completeness before atomic rename, cleans up incomplete/cancelled files, and supports `resume=True` when the server honors `Range`.
- **Resilience & safety**: Bounded concurrency, exponential backoff with jitter, HTTP `429` `Retry-After` handling, bounded in-memory TTL metadata cache, and secret redaction in logs and exceptions.

## Requirements

- Python **3.10+**
- `httpx >= 0.27.0, < 1.0.0`

## Installation

```bash
pip install apimusicbot
```

Optional platform extras:

```bash
pip install "apimusicbot[spotify]"     # spotipy fallback when SPOTIFY_CLIENT_ID/SECRET are set
pip install "apimusicbot[apple]"       # beautifulsoup4 HTML parser fallback
pip install "apimusicbot[soundcloud]"  # yt-dlp fallback for SoundCloud / YouTube formats
pip install "apimusicbot[telegram]"    # pyrofork for caller-authenticated t.me/ links
pip install "apimusicbot[all]"         # all non-Telegram optional extractors
```

See [docs/installation.md](docs/installation.md) for details.

## Quick Start

```python
import asyncio
from apimusicbot import MusicBot

async def main():
    async with MusicBot() as music:
        results = await music.search("Arijit Singh")
        for song in results:
            print(song)

asyncio.run(main())
```

## Streaming Audio Chunk-by-Chunk

```python
import asyncio
from apimusicbot import MusicBot

async def main():
    async with MusicBot() as music:
        async with await music.get_stream("dQw4w9WgXcQ") as stream:
            async for chunk in stream.iter_chunks():
                process_audio_chunk(chunk)

asyncio.run(main())
```

Chunked delivery keeps client RAM usage bounded and enables byte-range seeking (`range_start`, `range_end`), though it does not eliminate server bandwidth, network transfer, or API concurrency limits.

## Downloading Media

```python
async with MusicBot() as music:
    result = await music.download("dQw4w9WgXcQ", "downloads/song.mp3")
    print(result.path, result.bytes_written, result.verified)
```

## Metadata, Playlists, and Platform Clients

```python
from apimusicbot import AppleMusic, Instagram, SoundCloud, Spotify, Telegram, YouTube

async with MusicBot() as music:
    track = await music.get_details("dQw4w9WgXcQ")
    playlist = await music.get_playlist("https://www.youtube.com/playlist?list=PL4fGSI1pDJn6puJdseH2Rt9sMvt9E2M4i", limit=5)
    spotify_track = await music.resolve_url("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT")
    await music.prefetch_bulk(["dQw4w9WgXcQ"])
```

## Platform Compatibility Matrix

| Platform | Search | Details | Playlist | Formats | Stream | Download | Resolve URL | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **YouTube** | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Full API + Telegram-backed cache delivery & `Range` support |
| **Spotify** | No | Yes | Yes | Preview | Preview | No | Yes | Metadata, playlists, & 30s official preview (`get_preview_stream`); no full-track DRM stream |
| **Apple Music** | No | Yes | Yes | No | No | No | Yes | Metadata & playlist listing only; no direct audio stream |
| **Instagram** | No | Yes | No | Yes | API | API | Yes | Public reels/posts via API `/api/get` & `/download`; private/expired links fail |
| **Telegram** | No | With client | No | No | No | With client | Yes | Direct `t.me/...` links require a caller-supplied Pyrogram/Pyrofork client; API song DB needs no Telegram creds |
| **SoundCloud** | No | Yes | No | Yes | API | API / `yt-dlp` | Yes | Uses API first; optional `yt-dlp` fallback |
| **AllSupport (29 others)** | No | API | No | API | API | API | Yes | JioSaavn, Deezer, Gaana, Resso, TikTok, X/Twitter, Facebook, Tidal, Bandcamp, etc. via `/api/get` |

Full details in [docs/platforms.md](docs/platforms.md) and [docs/api_reference.md](docs/api_reference.md).

## Authentication & Security Notes

- `MusicBot()` ships with `DEFAULT_API_URL = "https://www.riteshyt.in"` and `DEFAULT_API_KEY` from `AloneMusic/platforms/Youtube.py` so default usage requires no manual configuration.
- **Public package caveat:** Any credential embedded in a public Python distribution can be extracted from source or wheels. Override with `APIMUSICBOT_API_KEY` / `APIMUSICBOT_API_URL` (or `Config(api_key=..., api_url=...)`) in production.
- **Telegram-backed song DB:** Indexed tracks are served via `/downloads/{api_key}/{vidid}.{ext}` and `/download` on the AloneMusic API. `apimusicbot` never exposes or bundles Telegram bot tokens, session strings, or MongoDB credentials, and does not keep a persistent local MP3/M4A cache by default.
- API keys are automatically redacted from logs and exception messages.

## Rate Limits & API Availability

- Requires reachability to `https://www.riteshyt.in` (or `https://api.riteshyt.in`; note that bare `https://riteshyt.in` returns Cloudflare `530`).
- Safe `GET` requests automatically respect HTTP `429` + `Retry-After` using exponential backoff with jitter, and concurrency is bounded via `Config.max_concurrency` (default `8`).

## Troubleshooting & Known Limitations

See [docs/troubleshooting.md](docs/troubleshooting.md).

## License & Attribution

Released under the [MIT License](LICENSE). Derived from and built around [TheAloneTeam/AloneMusic](https://github.com/TheAloneTeam/AloneMusic).

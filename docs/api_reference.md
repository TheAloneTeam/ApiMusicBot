# API Reference

## `MusicBot`

`MusicBot(config=None, *, api_url=None, api_key=None, http_client=None, telegram_client=None)`

Async context manager (`async with MusicBot() as music:`) that manages connection pooling, bounded concurrency, retries, and an optional bounded metadata `TTLCache`.

### Methods

- `await music.search(query, *, platform="youtube", limit=10)` -> `list[SearchResult]`
- `await music.get_details(identifier, *, platform=None, extended=False)` -> `Track`
- `await music.get_playlist(identifier, *, platform=None, limit=25)` -> `Playlist`
- `await music.get_formats(identifier, *, platform=None)` -> `list[MediaFormat]`
- `await music.get_stream(identifier, *, platform=None, media_type="audio", range_start=None, range_end=None, chunk_size=None, prefetch=False)` -> `AudioStream`
- `await music.download(identifier, destination=None, *, platform=None, media_type="audio", overwrite=False, resume=False, progress=None)` -> `DownloadResult`
- `await music.resolve_url(url, *, platform=None)` -> `Track`
- `await music.prefetch_bulk(identifiers, *, platform="youtube", media_type="audio")` -> `dict[str, Any]`
- `await music.get_mix(query_or_id, *, limit=15)` -> `list[SearchResult]`
- `await music.get_lyrics(query)` -> `LyricsResult`
- `music.detect_platform(identifier_or_url)` -> `str`
- `music.get_capabilities(platform=None)` -> `PlatformCapabilities | dict[str, PlatformCapabilities]`
- `music.supported_platforms()` -> `list[str]`
- `await music.clear_cache()` -> `None`
- `await music.close()` -> `None`

## Platform Clients

Standalone classes importable from `apimusicbot`:

- `YouTube`
- `Spotify`
- `AppleMusic`
- `Instagram`
- `Telegram`
- `SoundCloud`

All platform adapters can be used via `MusicBot` (e.g. `music.youtube`, `music.spotify`) or standalone (`async with YouTube() as yt:`).

## Streaming (`AudioStream`)

```python
async with await music.get_stream("dQw4w9WgXcQ", range_start=0, range_end=65535) as stream:
    async for chunk in stream.iter_chunks():
        ...
```

Properties:
- `status_code`: HTTP status (`200` or `206`)
- `is_partial`: `True` when server returns `206 Partial Content`
- `content_type`: MIME type (e.g. `audio/mp4`, `audio/mpeg`)
- `content_length`: response body length in bytes
- `total_size`: total resource size parsed from `Content-Range` or `Content-Length`
- `accepts_ranges`: whether byte-range seeking is supported
- `bytes_read`: cumulative bytes yielded so far

## Exceptions

- `APIMusicBotError` (base)
  - `ValidationError` (also inherits `ValueError`)
  - `APIError` (`status_code`, `endpoint`)
    - `AuthenticationError` (HTTP `401` / `403`, or missing Telegram client)
    - `RateLimitError` (HTTP `429`, includes `retry_after`)
    - `NotFoundError` (HTTP `404`)
  - `UnsupportedPlatformError`
  - `UnsupportedOperationError`
  - `StreamError`
  - `DownloadError`

## Verified Backend Endpoints (`https://www.riteshyt.in`)

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/search` | `GET` | Search YouTube tracks (`query` / `q`, `limit`, `api_key`) |
| `/details` | `GET` | Fetch track metadata (`link`, `api_key`) |
| `/playlist` | `GET` | Fetch playlist items (`link`, `limit`, `api_key`) |
| `/api/get` | `GET` | Multi-platform extractor metadata & formats (`url`, `api_key`) |
| `/downloads/{api_key}/{vidid}.{ext}` | `GET` | Cached / Telegram-backed media stream with HTTP `Range` support |
| `/download` | `GET` | Query-based media stream (`query`, `dl_type`, `api_key`) or prefetch (`prefetch=true`) |
| `/prefetch_bulk` | `POST` | Bulk prefetch queue (`{"queries": [...], "dl_type": "audio" \| "video"}`) |
| `/api/mix` | `GET` | Related/mix recommendations (`query`, `limit`, `api_key`) |
| `/api/lyrics` | `GET` | Synchronized lyrics lookup (`q`, `api_key`) |

# Changelog

All notable changes to `apimusicbot` will be documented in this file.

## [0.1.0] - 2026-12-03

### Added
- Initial standalone release of `apimusicbot`, extracted and refactored from `TheAloneTeam/AloneMusic`.
- Unified async `MusicBot` client with context-managed connection pooling (`httpx.AsyncClient`).
- Centralized `Config` module using the default `https://www.riteshyt.in` endpoint and overridable environment variables.
- Explicit platform adapters and capability matrix:
  - `YouTube`: search, metadata details, playlists, formats, chunked HTTP Range streaming, verified `.part` downloads, single/bulk prefetch, mix, and lyrics.
  - `Spotify`: metadata, playlists/albums/artists, format listing, and official 30s preview streaming (explicitly marks full-track direct downloads as unsupported).
  - `AppleMusic`: metadata and playlist track resolution (explicitly marks direct streaming/downloading as unsupported).
  - `Instagram`: API-delegated metadata, formats, streaming, and downloads via `/api/get` and `/download`.
  - `Telegram`: link resolution and optional caller-authenticated Pyrogram/Pyrofork media downloads without bundled tokens/sessions.
  - `SoundCloud`: API-delegated metadata/streams with optional `yt-dlp` fallback.
  - Additional `AllSupport` platforms via `PlatformRegistry` and `APIDelegatedMediaPlatform`.
- Chunked `AudioStream` with `Range` / `206 Partial Content` support, bounded memory iteration, cancellation cleanup, and safe retries with HTTP `429` `Retry-After` handling.
- Bounded in-memory `TTLCache` for metadata and secret redaction in logs/exceptions.
- Automated unit and live integration test suites, examples, and documentation.

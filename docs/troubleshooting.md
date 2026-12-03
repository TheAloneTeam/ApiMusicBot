# Troubleshooting

## `UnsupportedOperationError` on Spotify or Apple Music

**Cause:** Calling `get_stream()` or `download()` directly on a Spotify or Apple Music URL.

**Explanation:** Spotify and Apple Music do not expose direct full-track audio files through `apimusicbot` (Spotify may provide a 30-second MP3 preview via `music.spotify.get_preview_stream(url)`). `apimusicbot` refuses to pretend metadata lookup is an audio download.

**Solution:** Resolve metadata first via `track = await music.resolve_url(url)`, then search YouTube explicitly (`await music.search(f"{track.title} {track.artist or ''}")`) if you want an audio stream.

## `AuthenticationError` on Telegram Links

**Cause:** Calling `music.download("https://t.me/...")` without providing an authenticated Pyrogram/Pyrofork client.

**Solution:** `apimusicbot` does not bundle bot tokens or session strings. Pass your own authenticated client: `await music.telegram.download(url, dest, telegram_client=app)`. Note that Telegram-backed cached YouTube tracks are served via the HTTP API without needing Telegram credentials.

## HTTP `530` on `https://riteshyt.in`

**Cause:** The bare apex domain `https://riteshyt.in` returns Cloudflare `530`.

**Solution:** Use the default `https://www.riteshyt.in` (or `https://api.riteshyt.in`), which are already configured as `DEFAULT_API_URL` and `SECONDARY_API_URL`.

## `RateLimitError` (HTTP `429`)

**Cause:** Too many concurrent requests or exceeding API quota.

**Solution:** `apimusicbot` automatically retries `GET` requests on HTTP `429` honoring `Retry-After`. Reduce `Config(max_concurrency=...)`, enable `cache_enabled=True`, or use `prefetch_bulk()` before streaming queues.

## `/formats` returns `404`

The live server at `www.riteshyt.in` returns `404` on `/formats`. `YouTube.get_formats()` automatically falls back to `/api/get` (which returns rich `formats` metadata) and optionally to local `yt-dlp` if installed (`apimusicbot[ytdlp]`).

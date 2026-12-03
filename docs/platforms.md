# Platform Compatibility Matrix

Every module in `AloneMusic/platforms/` was audited to verify real capabilities, API dependencies, and limitations. `apimusicbot` exposes explicit capability metadata via `music.get_capabilities(platform)` rather than pretending metadata resolution is equivalent to audio downloading.

## Primary Platforms

| Platform | Class / Adapter | Search | Details | Playlist | Formats | Streaming | Download | Resolve URL | Notes / Limitations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **YouTube** | `YouTube` | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Full support via AloneMusic API (`/search`, `/details`, `/playlist`, `/api/get`, `/downloads/{key}/{id}.{ext}`, `/download`, `/prefetch_bulk`). Supports HTTP `Range` (`206`). |
| **Spotify** | `Spotify` | No | Yes | Yes | Preview only | Preview only (`get_preview_stream`) | No | Yes | Returns track/playlist/album/artist metadata and official 30s MP3 preview URLs where present. Does **not** supply full-track DRM streams. |
| **Apple Music** | `AppleMusic` | No | Yes | Yes | No | No | No | Yes | Metadata and playlist track listings via `/api/get`, `/playlist`, and HTML meta fallback. Does **not** supply audio streams. |
| **Instagram** | `Instagram` | No | Yes | No | Yes | Yes (via API) | Yes (via API) | Yes | Delegates to `/api/get` and `/download`. Private, login-walled, or expired reels fail with `NotFoundError` / `APIError`. |
| **Telegram** | `Telegram` | No | Yes (with client) | No | No | No | Yes (with client) | Yes | `t.me/...` links require a caller-supplied authenticated Pyrogram/Pyrofork client. API-indexed songs in the Telegram-backed DB are served automatically via YouTube/API endpoints without Telegram credentials. |
| **SoundCloud** | `SoundCloud` | No | Yes | No | Yes | Yes (via API) | Yes (API or `yt-dlp`) | Yes | Tries `/api/get` + `/download` first; falls back to optional `yt-dlp` if installed (`apimusicbot[soundcloud]`). |

## Additional API-Delegated Platforms (`AllSupport`)

`AloneMusic/platforms/` includes wrappers around `AllSupport` for 29 additional media URLs. `apimusicbot` preserves URL detection and API-delegated `resolve_url`, `get_details`, `get_formats`, `get_stream`, and `download` through `APIDelegatedMediaPlatform` (`/api/get` and `/download`):

- **Music / Audio**: `jiosaavn`, `deezer`, `gaana`, `resso`, `tidal`, `audiomack`, `bandcamp`, `boomplay`, `mixcloud`, `anghami`
- **Video / Social**: `tiktok`, `twitter` (`x.com`), `facebook`, `bilibili`, `pinterest`, `terabox`, `dailymotion`, `reddit`, `snapchat`, `twitch`, `kick`, `threads`, `tumblr`, `vimeo`, `vk`, `rumble`, `streamable`, `okru`, `coub`

> **Note:** Availability of any API-delegated platform depends on the upstream AloneMusic API extractors at `www.riteshyt.in`. If the backend returns HTTP `404` for a URL, `apimusicbot` raises `NotFoundError` instead of fabricating placeholder results. `AloneMusic/platforms/Carbon.py` (code-snippet image generator) is intentionally excluded as it is not a music/media platform.

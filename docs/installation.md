# Installation & Dependencies

## Requirements

- Python **3.10+** (tested on Python 3.11)
- Core runtime dependency: `httpx >= 0.27.0, < 1.0.0`

## Basic Installation

Install from PyPI (once published) or from a locally built wheel:

```bash
pip install apimusicbot
```

Or from a local wheel/source checkout:

```bash
pip install dist/apimusicbot-0.1.0-py3-none-any.whl
```

## Optional Platform Extras

`apimusicbot` keeps platform-specific heavy dependencies optional so minimal installations only pull `httpx`:

| Extra | Dependency | Purpose |
| --- | --- | --- |
| `apimusicbot[spotify]` | `spotipy>=2.23.0` | Official Spotify Web API fallback when `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET` are provided |
| `apimusicbot[apple]` | `beautifulsoup4>=4.12.0` | HTML OpenGraph parser fallback for Apple Music pages (regex fallback works without it) |
| `apimusicbot[soundcloud]` / `apimusicbot[ytdlp]` | `yt-dlp>=2024.1.0` | Local fallback for YouTube format listing and SoundCloud extraction when API returns 404 |
| `apimusicbot[telegram]` | `pyrofork>=2.3.0` | Required only if passing an authenticated Pyrogram/Pyrofork client to download `t.me/...` message links directly |
| `apimusicbot[all]` | `spotipy`, `beautifulsoup4`, `yt-dlp` | Installs all non-Telegram optional extractors |
| `apimusicbot[dev]` | `pytest`, `pytest-asyncio`, `ruff`, `mypy`, `build` | Development, linting, type checking, and packaging tools |

Example:

```bash
pip install "apimusicbot[spotify,soundcloud]"
```

## Configuration & Environment Variables

`MusicBot()` works out of the box with zero configuration using the default public AloneMusic API configuration (`https://www.riteshyt.in`). You can override defaults via environment variables or `Config`:

- `APIMUSICBOT_API_URL` (also checks `API_URL`, `ALONE_API_URL`, `RITESH_API_URL`)
- `APIMUSICBOT_API_KEY` (also checks `API_KEY`, `ALONE_API_KEY`, `RITESH_API_KEY`)
- `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET` (optional, for `spotipy` fallback)

> **Security Note:** Default credentials embedded in a public client-side Python package can be extracted by anyone inspecting the installed package. Use environment variables or `Config(api_key=...)` for your own dedicated API key in production.

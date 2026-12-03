# APIMusicBot

**Standalone async multi-platform music search, metadata, chunked audio/video streaming, and download client.**

```bash
pip install apimusicbot
```

## Quick Start

```python
import asyncio
from apimusicbot import MusicBot

async def main():
    async with MusicBot() as bot:
        track = await bot.get_track("Blinding Lights")
        print(track.title, track.artist, track.platform)

asyncio.run(main())
```

## Key Features

- **One-Command Install**: `pip install apimusicbot` includes all platform extractors and the built-in web UI.
- **Audio & Video Support**: Resolve and stream both audio and video tracks.
- **Multi-Platform**: YouTube, Spotify, Apple Music, SoundCloud, Instagram, and Telegram.
- **Zero Mandatory API Key**: Works out-of-the-box without requiring an external API key.
- **Built-in Web UI**: Run `apimusicbot` to launch the local web player and search interface.

## Next Steps

- [Getting Started](getting-started.md)
- [Installation](installation.md)
- [Python API Reference](api-reference.md)
- [Code Examples](code-examples.md)

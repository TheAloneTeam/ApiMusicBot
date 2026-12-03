# Quick Start

## Python Async Client

```python
import asyncio
from apimusicbot import MusicBot

async def main():
    async with MusicBot() as bot:
        track = await bot.get_track("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        print(f"Title: {track.title}")
        print(f"Platform: {track.platform}")

asyncio.run(main())
```

## CLI & Web UI

```bash
# Launch the built-in website & audio/video player
apimusicbot

# Search from the command line
apimusicbot search "Blinding Lights"
```

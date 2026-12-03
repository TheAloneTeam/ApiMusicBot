# Code Examples

## 1. Search & Print Metadata

```python
import asyncio
from apimusicbot import MusicBot

async def main():
    async with MusicBot() as bot:
        track = await bot.get_track("Blinding Lights")
        print(track.title, "-", track.artist)

asyncio.run(main())
```

## 2. Launch Built-in Web UI

```bash
apimusicbot web --host 127.0.0.1 --port 8080
```

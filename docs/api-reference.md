# Python API Reference

## `MusicBot`

The primary async client exported from `apimusicbot`:

```python
from apimusicbot import Config, MusicBot
```

### Constructor

```python
MusicBot(config: Config | None = None, api_url: str | None = None, api_key: str | None = None)
```

Use as an async context manager:

```python
async with MusicBot() as bot:
    ...
```

### Core Methods

- `await bot.get_track(query: str)` — Search or resolve metadata for a track query or URL.
- `await bot.get_stream_url(query: str, video: bool = False)` — Resolve an audio or video stream URL.
- `await bot.close()` — Close underlying HTTP connections.

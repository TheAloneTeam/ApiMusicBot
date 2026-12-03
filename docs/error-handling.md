# Error Handling

APIMusicBot defines typed exceptions in `apimusicbot.exceptions` and redacts any sensitive query parameters from error messages automatically.

```python
from apimusicbot import MusicBot

async with MusicBot() as bot:
    try:
        track = await bot.get_track("nonexistent")
    except Exception as exc:
        print("Handled error:", exc)
```

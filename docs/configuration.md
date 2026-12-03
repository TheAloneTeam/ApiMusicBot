# Configuration

`apimusicbot.config.Config` centralizes timeouts, retries, concurrency, and optional credentials:

```python
from apimusicbot import Config, MusicBot

cfg = Config(
    connect_timeout=10.0,
    read_timeout=60.0,
    max_retries=3,
    allow_local_ytdlp_fallback=True,
)
bot = MusicBot(config=cfg)
```

No API key is required by default.

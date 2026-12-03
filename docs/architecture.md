# Architecture

- `apimusicbot/client.py` — `MusicBot` async facade
- `apimusicbot/transport.py` — `httpx` async transport with retries
- `apimusicbot/streaming.py` — chunked streaming helpers
- `apimusicbot/platforms/` — platform-specific resolvers
- `apimusicbot/web/` — built-in HTTP server and web UI
- `apimusicbot/cli.py` — `apimusicbot` CLI entry point

"""Lightweight HTTP server for the ApiMusicBot website and audio/video search API."""

from __future__ import annotations

import asyncio
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from apimusicbot.client import MusicBot

_WEB_DIR = Path(__file__).resolve().parent
_INDEX_HTML = _WEB_DIR / "index.html"


async def _fetch_track(query: str, media_type: str = "audio") -> dict[str, Any]:
    is_video = media_type.lower() == "video"
    async with MusicBot() as client:
        track = await client.get_track(query)
        stream_url = None
        try:
            stream_url = await client.get_stream_url(query, video=is_video)
        except Exception:  # noqa: BLE001
            stream_url = track.url

        return {
            "title": track.title,
            "artist": track.artist,
            "platform": track.platform,
            "duration": track.duration,
            "url": track.url,
            "stream_url": stream_url,
            "media_type": "video" if is_video else "audio",
            "thumbnail": getattr(track, "thumbnail", None),
        }


class ApiMusicBotHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the ApiMusicBot web UI and JSON API."""

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, status: int, html: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)

        if parsed.path in ("/", "/index.html"):
            if _INDEX_HTML.exists():
                self._send_html(HTTPStatus.OK, _INDEX_HTML.read_bytes())
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "index.html not found"})
            return

        if parsed.path == "/api/health":
            self._send_json(
                HTTPStatus.OK,
                {"status": "ok", "service": "apimusicbot", "media": ["audio", "video"]},
            )
            return

        if parsed.path == "/api/search":
            params = parse_qs(parsed.query)
            query = (params.get("q") or [""])[0].strip()
            media_type = (params.get("type") or ["audio"])[0].strip().lower()
            if not query:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Missing query parameter 'q'"})
                return
            try:
                result = asyncio.run(_fetch_track(query, media_type=media_type))
                self._send_json(HTTPStatus.OK, result)
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})


def create_server(host: str = "127.0.0.1", port: int = 8080) -> ThreadingHTTPServer:
    """Create a configured ``ThreadingHTTPServer`` instance."""
    return ThreadingHTTPServer((host, port), ApiMusicBotHandler)


def run_server(host: str = "127.0.0.1", port: int = 8080) -> None:
    """Start the ApiMusicBot web server and block until interrupted."""
    server = create_server(host=host, port=port)
    print(f"ApiMusicBot website running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

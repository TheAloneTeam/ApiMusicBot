"""Tests for the ApiMusicBot web server and CLI."""

from __future__ import annotations

import json
import threading
from urllib.request import urlopen

from apimusicbot.web.server import create_server


def test_web_server_serves_index_and_health() -> None:
    server = create_server(host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urlopen(f"http://127.0.0.1:{port}/") as resp:
            assert resp.status == 200
            html = resp.read().decode("utf-8")
            assert "ApiMusicBot" in html
            assert "pip install apimusicbot" in html

        with urlopen(f"http://127.0.0.1:{port}/api/health") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data == {"status": "ok", "service": "apimusicbot", "media": ["audio", "video"]}
    finally:
        server.shutdown()
        server.server_close()

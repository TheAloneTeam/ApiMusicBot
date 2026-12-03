"""Command-line interface for ApiMusicBot."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Sequence

from apimusicbot.client import MusicBot


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="apimusicbot",
        description="ApiMusicBot CLI & Web UI — search, inspect, and stream music.",
    )
    sub = parser.add_subparsers(dest="command")

    web_parser = sub.add_parser("web", help="Start the ApiMusicBot website and API server.")
    web_parser.add_argument("--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1)")
    web_parser.add_argument("--port", type=int, default=8080, help="Port to bind (default: 8080)")

    search_parser = sub.add_parser("search", help="Search for a track by query or URL.")
    search_parser.add_argument("query", help="Search query or track URL")
    search_parser.add_argument("--json", action="store_true", help="Output raw JSON")

    return parser


async def _run_search(query: str, as_json: bool) -> int:
    async with MusicBot() as client:
        track = await client.get_track(query)
        if as_json:
            print(json.dumps(track.__dict__, default=str, indent=2))
        else:
            print(f"Title   : {track.title}")
            print(f"Artist  : {track.artist or 'Unknown'}")
            print(f"Platform: {track.platform}")
            print(f"Duration: {track.duration or 'N/A'}")
            print(f"URL     : {track.url}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the ``apimusicbot`` console script."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command is None or args.command == "web":
        from apimusicbot.web.server import run_server

        host = getattr(args, "host", "127.0.0.1")
        port = getattr(args, "port", 8080)
        run_server(host=host, port=port)
        return 0

    if args.command == "search":
        return asyncio.run(_run_search(args.query, args.json))

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())

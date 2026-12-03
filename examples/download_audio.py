"""Verified disk download example with progress reporting."""

import asyncio
from pathlib import Path

from apimusicbot import MusicBot


def show_progress(written: int, total: int | None) -> None:
    if total:
        pct = (written / total) * 100
        print(f"\rDownloaded {written}/{total} bytes ({pct:.1f}%)", end="", flush=True)
    else:
        print(f"\rDownloaded {written} bytes", end="", flush=True)


async def main() -> None:
    dest = Path("downloads/rick_astley.mp3")
    async with MusicBot() as music:
        result = await music.download(
            "dQw4w9WgXcQ",
            destination=dest,
            progress=show_progress,
        )
        print(f"\nSaved verified file to {result.path} ({result.bytes_written} bytes)")


if __name__ == "__main__":
    asyncio.run(main())

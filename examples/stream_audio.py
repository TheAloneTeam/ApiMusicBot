"""Incremental chunked audio streaming example (without buffering full track in RAM)."""

import asyncio

from apimusicbot import MusicBot


def process_audio_chunk(chunk: bytes) -> None:
    # Replace with audio player / pipe / ffmpeg stdin write
    _ = len(chunk)


async def main() -> None:
    async with MusicBot() as music:
        async with await music.get_stream("dQw4w9WgXcQ") as stream:
            print(
                f"Content-Type={stream.content_type}, "
                f"Total={stream.total_size} bytes, "
                f"RangeSupport={stream.accepts_ranges}"
            )
            async for chunk in stream.iter_chunks():
                process_audio_chunk(chunk)
            print(f"Streamed {stream.bytes_read} bytes")


if __name__ == "__main__":
    asyncio.run(main())

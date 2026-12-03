"""Multi-platform URL detection, capability inspection, and resolution example."""

import asyncio

from apimusicbot import MusicBot, UnsupportedOperationError


async def main() -> None:
    urls = [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT",
        "https://music.apple.com/us/album/never-gonna-give-you-up/1559781776?i=1559781781",
    ]
    async with MusicBot() as music:
        for url in urls:
            platform = music.detect_platform(url)
            caps = music.get_capabilities(platform)
            track = await music.resolve_url(url)
            print(f"[{platform}] {track.title} (direct_stream={caps.stream})")
            if not caps.stream:
                try:
                    await music.get_stream(url)
                except UnsupportedOperationError as exc:
                    print(f"  Expected unsupported operation: {exc}")


if __name__ == "__main__":
    asyncio.run(main())

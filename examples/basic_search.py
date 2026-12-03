"""Basic song search example matching the APIMusicBot quickstart."""

import asyncio

from apimusicbot import MusicBot


async def main() -> None:
    async with MusicBot() as music:
        results = await music.search("Arijit Singh", limit=5)
        for song in results:
            print(song)


if __name__ == "__main__":
    asyncio.run(main())

"""Playlist metadata and bulk prefetching example."""

import asyncio

from apimusicbot import MusicBot


async def main() -> None:
    playlist_url = "https://www.youtube.com/playlist?list=PL4fGSI1pDJn6puJdseH2Rt9sMvt9E2M4i"
    async with MusicBot() as music:
        playlist = await music.get_playlist(playlist_url, limit=5)
        print(f"Playlist {playlist.id} ({len(playlist)} items):")
        for idx, track in enumerate(playlist.tracks, start=1):
            print(f"  {idx}. {track.title} [{track.duration_text}]")

        vid_ids = [t.id for t in playlist.tracks if t.id]
        if vid_ids:
            status = await music.prefetch_bulk(vid_ids)
            print("Bulk prefetch:", status)


if __name__ == "__main__":
    asyncio.run(main())

# Music Search

Search by song title, artist, or direct URL using `MusicBot.get_track()`:

```python
async with MusicBot() as bot:
    track = await bot.get_track("Starboy The Weeknd")
    print(track.title, track.url)
```

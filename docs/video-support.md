# Video Support

Resolve a video stream URL by passing `video=True`:

```python
async with MusicBot() as bot:
    video_url = await bot.get_stream_url("Blinding Lights", video=True)
    print(video_url)
```

In the built-in Web UI (`apimusicbot`), select **Video** mode to play video directly in your browser.

# Audio Streaming

Resolve an audio stream URL or stream chunks asynchronously:

```python
async with MusicBot() as bot:
    audio_url = await bot.get_stream_url("Blinding Lights", video=False)
    print(audio_url)
```

In the built-in Web UI (`apimusicbot`), select **Audio** mode to play audio directly in your browser.

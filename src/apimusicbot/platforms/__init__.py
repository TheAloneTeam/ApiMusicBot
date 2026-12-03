"""Platform adapters for apimusicbot."""

from .apple_music import AppleMusicClient
from .base import BasePlatform
from .generic import EXTRA_PLATFORM_PATTERNS, APIDelegatedMediaPlatform
from .instagram import InstagramClient
from .soundcloud import SoundCloudClient
from .spotify import SpotifyClient
from .telegram import TelegramClient
from .youtube import YouTubeClient

__all__ = [
    "APIDelegatedMediaPlatform",
    "AppleMusicClient",
    "BasePlatform",
    "EXTRA_PLATFORM_PATTERNS",
    "InstagramClient",
    "SoundCloudClient",
    "SpotifyClient",
    "TelegramClient",
    "YouTubeClient",
]

"""Instagram platform adapter backed by the AloneMusic API."""

from __future__ import annotations

import re

from ..models import PlatformCapabilities
from .generic import APIDelegatedMediaPlatform


class InstagramClient(APIDelegatedMediaPlatform):
    """Instagram adapter for reels/posts via the AloneMusic API.

    Public media links are resolved through ``/api/get`` and ``/download``.
    Private, expired, or rate-limited Instagram posts cannot be fetched without
    valid server-side access and will raise :class:`~apimusicbot.NotFoundError`
    or :class:`~apimusicbot.APIError`.
    """

    name = "instagram"
    url_patterns = (re.compile(r"(?:instagram\.com|instagr\.am)/", re.IGNORECASE),)
    capabilities = PlatformCapabilities(
        platform="instagram",
        search=False,
        details=True,
        playlist=False,
        formats=True,
        stream=True,
        download=True,
        resolve_url=True,
        prefetch=False,
        requires_auth=False,
        direct_media_available=True,
        notes=(
            "Uses AloneMusic API (/api/get and /download). Private, expired, "
            "or login-walled Instagram URLs fail rather than returning fabricated data."
        ),
    )

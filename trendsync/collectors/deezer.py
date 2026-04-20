"""
Deezer Collector
=================
Fetches trending tracks and chart data from the Deezer public API.

Endpoints used:
- ``GET /chart/0/tracks`` — global top 10 tracks
- ``GET /search/track`` — track search
- ``GET /track/{id}`` — individual track metadata

Note:
    Most Deezer chart and search endpoints are publicly accessible without
    authentication.  The ``DEEZER_ACCESS_TOKEN`` is only required for
    user-specific operations (e.g., editing playlists).

Prerequisites (optional):
    - DEEZER_APP_ID
    - DEEZER_SECRET
    - DEEZER_ACCESS_TOKEN
"""

from __future__ import annotations

import logging
from typing import Any

import requests

from trendsync.config.settings_manager import Settings

logger = logging.getLogger(__name__)

_API_BASE = "https://api.deezer.com"


class DeezerCollector:
    """Fetch trending tracks and search results from Deezer."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or Settings()
        self._session = requests.Session()
        self._session.headers.update({"Accept": "application/json"})

    # ── Public API ────────────────────────────────────────────────────────

    def fetch_trending(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return the current global Deezer chart tracks.

        Args:
            limit: Maximum number of tracks (max 100).

        Returns:
            List of partial Track dicts.
        """
        limit = min(limit, 100)
        tracks: list[dict[str, Any]] = []
        try:
            resp = self._session.get(
                f"{_API_BASE}/chart/0/tracks",
                params={"limit": limit},
                timeout=10,
            )
            resp.raise_for_status()
            for item in resp.json().get("data", []):
                tracks.append(self._normalize(item))
        except Exception as exc:
            logger.error("DeezerCollector.fetch_trending failed: %s", exc)
        return tracks

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Search Deezer for tracks matching *query*.

        Args:
            query: Free-text search string.
            limit: Maximum results (max 100).

        Returns:
            List of partial Track dicts.
        """
        limit = min(limit, 100)
        tracks: list[dict[str, Any]] = []
        try:
            resp = self._session.get(
                f"{_API_BASE}/search/track",
                params={"q": query, "limit": limit},
                timeout=10,
            )
            resp.raise_for_status()
            for item in resp.json().get("data", []):
                tracks.append(self._normalize(item))
        except Exception as exc:
            logger.error("DeezerCollector.search failed: %s", exc)
        return tracks

    # ── Internal helpers ──────────────────────────────────────────────────

    @staticmethod
    def _normalize(raw: dict[str, Any]) -> dict[str, Any]:
        """Convert a raw Deezer track object to a partial Track dict."""
        artist = raw.get("artist") or {}
        album = raw.get("album") or {}
        return {
            "title": raw.get("title", ""),
            "artist": artist.get("name", ""),
            "album": album.get("title"),
            "isrc": raw.get("isrc"),
            "platform_ids": {
                "spotify_id": None,
                "youtube_id": None,
                "apple_music_id": None,
                "deezer_id": str(raw.get("id", "")),
                "tiktok_sound_id": None,
            },
            "metrics": {
                "deezer_fans": raw.get("rank"),  # Deezer "rank" is a popularity proxy
                "tiktok_mentions": None,
                "reels_usage": None,
                "twitter_mentions": None,
                "spotify_streams": None,
                "youtube_views": None,
                "apple_music_plays": None,
            },
        }

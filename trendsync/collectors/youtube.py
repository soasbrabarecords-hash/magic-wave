"""
YouTube Collector
==================
Wraps ``google-api-python-client`` to discover trending music videos.

Endpoints used:
- ``videos.list`` with ``chart=mostPopular`` and ``videoCategoryId=10`` (Music)
- ``search.list`` for keyword-based video searches

Prerequisites:
    Set the following env var (see .env.example):
    - YOUTUBE_API_KEY
"""

from __future__ import annotations

import logging
from typing import Any

from googleapiclient.discovery import build

from trendsync.config.settings_manager import Settings

logger = logging.getLogger(__name__)

_MUSIC_CATEGORY_ID = "10"


class YouTubeCollector:
    """Fetch trending music videos and search results from YouTube."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or Settings()
        self._youtube = self._build_client()

    # ── Client factory ────────────────────────────────────────────────────

    def _build_client(self) -> Any:
        api_key = self._settings.youtube_api_key
        if not api_key:
            raise EnvironmentError("YOUTUBE_API_KEY is not set.")
        return build("youtube", "v3", developerKey=api_key)

    # ── Public API ────────────────────────────────────────────────────────

    def fetch_trending(self, region_code: str = "US", limit: int = 50) -> list[dict[str, Any]]:
        """Return the top *limit* trending music videos on YouTube.

        Args:
            region_code: ISO 3166-1 alpha-2 country code (default ``"US"``).
            limit: Number of results (max 50 per API request).

        Returns:
            List of partial Track dicts.
        """
        limit = min(limit, 50)
        tracks: list[dict[str, Any]] = []
        try:
            request = self._youtube.videos().list(
                part="snippet,statistics",
                chart="mostPopular",
                videoCategoryId=_MUSIC_CATEGORY_ID,
                regionCode=region_code,
                maxResults=limit,
            )
            response = request.execute()
            for item in response.get("items", []):
                tracks.append(self._normalize(item))
        except Exception as exc:
            logger.error("YouTubeCollector.fetch_trending failed: %s", exc)
        return tracks

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Search YouTube for music videos matching *query*.

        Args:
            query: Free-text search string.
            limit: Maximum results (max 50).

        Returns:
            List of partial Track dicts.
        """
        limit = min(limit, 50)
        tracks: list[dict[str, Any]] = []
        try:
            request = self._youtube.search().list(
                part="snippet",
                q=query,
                type="video",
                videoCategoryId=_MUSIC_CATEGORY_ID,
                maxResults=limit,
            )
            response = request.execute()
            for item in response.get("items", []):
                video_id = item.get("id", {}).get("videoId")
                snippet = item.get("snippet", {})
                tracks.append({
                    "title": snippet.get("title", ""),
                    "artist": snippet.get("channelTitle", ""),
                    "album": None,
                    "isrc": None,
                    "platform_ids": {
                        "spotify_id": None,
                        "youtube_id": video_id,
                        "apple_music_id": None,
                        "deezer_id": None,
                        "tiktok_sound_id": None,
                    },
                    "metrics": {
                        "youtube_views": None,
                        "tiktok_mentions": None,
                        "reels_usage": None,
                        "twitter_mentions": None,
                        "spotify_streams": None,
                        "deezer_fans": None,
                        "apple_music_plays": None,
                    },
                })
        except Exception as exc:
            logger.error("YouTubeCollector.search failed: %s", exc)
        return tracks

    # ── Internal helpers ──────────────────────────────────────────────────

    @staticmethod
    def _normalize(raw: dict[str, Any]) -> dict[str, Any]:
        """Convert a raw YouTube video resource to a partial Track dict."""
        snippet = raw.get("snippet", {})
        stats = raw.get("statistics", {})
        views = stats.get("viewCount")
        return {
            "title": snippet.get("title", ""),
            "artist": snippet.get("channelTitle", ""),
            "album": None,
            "isrc": None,
            "platform_ids": {
                "spotify_id": None,
                "youtube_id": raw.get("id"),
                "apple_music_id": None,
                "deezer_id": None,
                "tiktok_sound_id": None,
            },
            "metrics": {
                "youtube_views": int(views) if views else None,
                "tiktok_mentions": None,
                "reels_usage": None,
                "twitter_mentions": None,
                "spotify_streams": None,
                "deezer_fans": None,
                "apple_music_plays": None,
            },
        }

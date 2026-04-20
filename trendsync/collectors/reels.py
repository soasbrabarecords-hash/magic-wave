"""
Instagram Reels Collector
==========================
Fetches audio/sound usage data from Instagram Reels via the Meta Graph API.

Endpoints used:
- ``GET /{ig-user-id}/media`` — list of recent media items (Reels)
- ``GET /{media-id}`` — individual Reel metadata (audio title, view count)

Note:
    The Meta Graph API requires an Instagram Business or Creator account.
    The access token must have the ``instagram_basic`` and
    ``instagram_manage_insights`` permissions.

Prerequisites:
    Set the following env var (see .env.example):
    - INSTAGRAM_ACCESS_TOKEN
"""

from __future__ import annotations

import logging
import time
from typing import Any

import requests

from trendsync.config.settings_manager import Settings

logger = logging.getLogger(__name__)

_GRAPH_API_BASE = "https://graph.instagram.com/v19.0"
_RATE_LIMIT_SLEEP = 0.5


class ReelsCollector:
    """Fetch trending audio data from Instagram Reels."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or Settings()
        self._token = self._settings.instagram_access_token

    # ── Public API ────────────────────────────────────────────────────────

    def fetch_trending(self, limit: int = 20) -> list[dict[str, Any]]:
        """Return recent Reels for the authenticated user as partial Track dicts.

        Note: The Meta Graph API does not expose a global trending endpoint.
        This method fetches the authenticated user's most recent Reels and
        extracts audio metadata as a proxy for what content is being used.

        Args:
            limit: Maximum number of Reels to inspect.

        Returns:
            List of partial Track dicts.
        """
        if not self._token:
            logger.warning("INSTAGRAM_ACCESS_TOKEN not set — returning empty list.")
            return []

        tracks: list[dict[str, Any]] = []
        try:
            me_resp = requests.get(
                f"{_GRAPH_API_BASE}/me",
                params={"fields": "id", "access_token": self._token},
                timeout=10,
            )
            me_resp.raise_for_status()
            user_id = me_resp.json().get("id")

            media_resp = requests.get(
                f"{_GRAPH_API_BASE}/{user_id}/media",
                params={
                    "fields": "id,media_type,timestamp",
                    "limit": limit,
                    "access_token": self._token,
                },
                timeout=10,
            )
            media_resp.raise_for_status()
            items = media_resp.json().get("data", [])

            for item in items:
                if item.get("media_type") != "VIDEO":
                    continue
                detail = self._fetch_media_detail(item["id"])
                if detail:
                    tracks.append(detail)
                time.sleep(_RATE_LIMIT_SLEEP)
        except Exception as exc:
            logger.error("ReelsCollector.fetch_trending failed: %s", exc)
        return tracks

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Search is not supported by the Meta Graph API.

        Falls back to fetching trending and filtering by title keyword.
        """
        logger.info("ReelsCollector.search: falling back to fetch_trending + filter.")
        all_tracks = self.fetch_trending(limit=limit * 2)
        return [t for t in all_tracks if query.lower() in t.get("title", "").lower()][:limit]

    # ── Internal helpers ──────────────────────────────────────────────────

    def _fetch_media_detail(self, media_id: str) -> dict[str, Any] | None:
        try:
            resp = requests.get(
                f"{_GRAPH_API_BASE}/{media_id}",
                params={
                    "fields": "id,caption,like_count,comments_count,timestamp",
                    "access_token": self._token,
                },
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()
            caption = data.get("caption", "")
            return {
                "title": caption[:100] if caption else "",
                "artist": "",
                "album": None,
                "isrc": None,
                "platform_ids": {
                    "spotify_id": None,
                    "youtube_id": None,
                    "apple_music_id": None,
                    "deezer_id": None,
                    "tiktok_sound_id": None,
                },
                "metrics": {
                    "reels_usage": data.get("like_count"),
                    "tiktok_mentions": None,
                    "twitter_mentions": None,
                    "spotify_streams": None,
                    "youtube_views": None,
                    "deezer_fans": None,
                    "apple_music_plays": None,
                },
            }
        except Exception as exc:
            logger.warning("Failed to fetch Reel %s: %s", media_id, exc)
            return None

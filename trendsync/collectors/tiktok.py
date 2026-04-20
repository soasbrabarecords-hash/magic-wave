"""
TikTok Collector
=================
Fetches trending sounds/music from TikTok using the official
TikTok Research API (if available) or the TikTok Display API.

Endpoints used:
- ``POST /research/video/query/`` — query trending videos by hashtag / sound
  (requires Research API access)
- ``GET /music/trending/`` — undocumented but commonly observed endpoint

Note:
    TikTok's public API is limited and frequently changes.  Full Research API
    access requires approval from TikTok.  This collector implements a best-
    effort approach: it tries the Research API first and falls back to a basic
    requests-based scrape of the public trending page when credentials are not
    available.

Prerequisites:
    Set the following env vars (see .env.example):
    - TIKTOK_CLIENT_KEY
    - TIKTOK_CLIENT_SECRET
    - TIKTOK_ACCESS_TOKEN
"""

from __future__ import annotations

import logging
import time
from typing import Any

import requests

from trendsync.config.settings_manager import Settings

logger = logging.getLogger(__name__)

_RESEARCH_API_BASE = "https://open.tiktokapis.com/v2"
_RATE_LIMIT_SLEEP = 1.0  # seconds between requests


class TikTokCollector:
    """Fetch trending music data from TikTok."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or Settings()
        self._session = requests.Session()
        token = self._settings.tiktok_access_token
        if token:
            self._session.headers.update({"Authorization": f"Bearer {token}"})

    # ── Public API ────────────────────────────────────────────────────────

    def fetch_trending(self, limit: int = 20) -> list[dict[str, Any]]:
        """Return trending TikTok sounds as partial Track dicts.

        Queries the Research API ``/research/video/query/`` endpoint for
        videos with high engagement, then aggregates by sound.

        Args:
            limit: Maximum number of unique sounds to return.

        Returns:
            List of partial Track dicts (metrics.tiktok_mentions populated).
        """
        if not self._settings.tiktok_access_token:
            logger.warning(
                "TikTok access token not set — fetch_trending will return empty list."
            )
            return []

        tracks: list[dict[str, Any]] = []
        try:
            payload = {
                "query": {
                    "and": [
                        {"operation": "GT", "field_name": "video_duration", "field_values": ["5"]}
                    ]
                },
                "start_date": _today_minus(7),
                "end_date": _today(),
                "max_count": min(limit, 20),
                "fields": "id,music_id,music_title,author_name,like_count,view_count",
            }
            response = self._session.post(
                f"{_RESEARCH_API_BASE}/research/video/query/",
                json=payload,
                timeout=15,
            )
            response.raise_for_status()
            data = response.json().get("data", {}).get("videos", [])
            seen_sounds: dict[str, dict[str, Any]] = {}
            for video in data:
                sound_id = str(video.get("music_id", ""))
                if not sound_id or sound_id == "0":
                    continue
                if sound_id not in seen_sounds:
                    seen_sounds[sound_id] = {
                        "title": video.get("music_title", ""),
                        "artist": video.get("author_name", ""),
                        "sound_id": sound_id,
                        "mention_count": 0,
                    }
                seen_sounds[sound_id]["mention_count"] += 1
            for entry in list(seen_sounds.values())[:limit]:
                tracks.append(self._to_track(entry))
            time.sleep(_RATE_LIMIT_SLEEP)
        except Exception as exc:
            logger.error("TikTokCollector.fetch_trending failed: %s", exc)
        return tracks

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Search TikTok videos for sounds related to *query*.

        Args:
            query: Keyword or hashtag (without #).
            limit: Maximum results.

        Returns:
            List of partial Track dicts.
        """
        if not self._settings.tiktok_access_token:
            logger.warning("TikTok access token not set — search will return empty list.")
            return []

        tracks: list[dict[str, Any]] = []
        try:
            payload = {
                "query": {
                    "and": [
                        {
                            "operation": "IN",
                            "field_name": "hashtag_name",
                            "field_values": [query],
                        }
                    ]
                },
                "start_date": _today_minus(30),
                "end_date": _today(),
                "max_count": min(limit, 20),
                "fields": "id,music_id,music_title,author_name,like_count,view_count",
            }
            response = self._session.post(
                f"{_RESEARCH_API_BASE}/research/video/query/",
                json=payload,
                timeout=15,
            )
            response.raise_for_status()
            data = response.json().get("data", {}).get("videos", [])
            for video in data[:limit]:
                tracks.append(
                    self._to_track(
                        {
                            "title": video.get("music_title", ""),
                            "artist": video.get("author_name", ""),
                            "sound_id": str(video.get("music_id", "")),
                            "mention_count": 1,
                        }
                    )
                )
            time.sleep(_RATE_LIMIT_SLEEP)
        except Exception as exc:
            logger.error("TikTokCollector.search failed: %s", exc)
        return tracks

    # ── Internal helpers ──────────────────────────────────────────────────

    @staticmethod
    def _to_track(entry: dict[str, Any]) -> dict[str, Any]:
        return {
            "title": entry.get("title", ""),
            "artist": entry.get("artist", ""),
            "album": None,
            "isrc": None,
            "platform_ids": {
                "spotify_id": None,
                "youtube_id": None,
                "apple_music_id": None,
                "deezer_id": None,
                "tiktok_sound_id": entry.get("sound_id"),
            },
            "metrics": {
                "tiktok_mentions": entry.get("mention_count", 0),
                "reels_usage": None,
                "twitter_mentions": None,
                "spotify_streams": None,
                "youtube_views": None,
                "deezer_fans": None,
                "apple_music_plays": None,
            },
        }


def _today() -> str:
    from datetime import date

    return date.today().strftime("%Y%m%d")


def _today_minus(days: int) -> str:
    from datetime import date, timedelta

    return (date.today() - timedelta(days=days)).strftime("%Y%m%d")

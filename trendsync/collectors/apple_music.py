"""
Apple Music Collector
======================
Fetches trending charts and searches the Apple Music catalog using the
Apple Music API (MusicKit on the Web).

Endpoints used:
- ``GET /v1/catalog/{storefront}/charts`` — top songs chart
- ``GET /v1/catalog/{storefront}/search`` — catalog search

Authentication:
    Apple Music uses JWT-based developer tokens signed with an ES256 private
    key downloaded from the Apple Developer Portal.

Prerequisites:
    Set the following env vars (see .env.example):
    - APPLE_MUSIC_KEY_ID
    - APPLE_MUSIC_TEAM_ID
    - APPLE_MUSIC_PRIVATE_KEY_PATH  (path to the .p8 file)
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import jwt
import requests

from trendsync.config.settings_manager import Settings

logger = logging.getLogger(__name__)

_API_BASE = "https://api.music.apple.com/v1"
_TOKEN_TTL_SECONDS = 15_777_000  # ~6 months (Apple's maximum)


class AppleMusicCollector:
    """Fetch trending tracks and search results from Apple Music."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or Settings()
        self._developer_token: str | None = None
        self._token_expiry: datetime = datetime.now(tz=timezone.utc)
        self._session = requests.Session()

    # ── Auth ──────────────────────────────────────────────────────────────

    def _get_developer_token(self) -> str | None:
        """Return a cached or freshly generated Apple Music developer token."""
        now = datetime.now(tz=timezone.utc)
        if self._developer_token and now < self._token_expiry:
            return self._developer_token

        key_id = self._settings.apple_music_key_id
        team_id = self._settings.apple_music_team_id
        key_path = self._settings.apple_music_private_key_path

        if not all([key_id, team_id, key_path]):
            logger.warning(
                "Apple Music credentials not fully set — collector disabled."
            )
            return None

        private_key_path = Path(key_path)
        if not private_key_path.exists():
            logger.error("Apple Music private key not found at: %s", key_path)
            return None

        try:
            private_key = private_key_path.read_text()
            payload = {
                "iss": team_id,
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(seconds=_TOKEN_TTL_SECONDS)).timestamp()),
            }
            token = jwt.encode(
                payload,
                private_key,
                algorithm="ES256",
                headers={"kid": key_id},
            )
            self._developer_token = token
            self._token_expiry = now + timedelta(seconds=_TOKEN_TTL_SECONDS - 60)
            return token
        except Exception as exc:
            logger.error("Failed to generate Apple Music developer token: %s", exc)
            return None

    def _headers(self) -> dict[str, str] | None:
        token = self._get_developer_token()
        if not token:
            return None
        return {"Authorization": f"Bearer {token}"}

    # ── Public API ────────────────────────────────────────────────────────

    def fetch_trending(
        self, storefront: str = "us", limit: int = 20
    ) -> list[dict[str, Any]]:
        """Return the top songs from the Apple Music chart.

        Args:
            storefront: Two-letter country code (default ``"us"``).
            limit: Number of results (max 25 per Apple API request).

        Returns:
            List of partial Track dicts.
        """
        headers = self._headers()
        if not headers:
            return []

        limit = min(limit, 25)
        tracks: list[dict[str, Any]] = []
        try:
            resp = self._session.get(
                f"{_API_BASE}/catalog/{storefront}/charts",
                params={"types": "songs", "limit": limit},
                headers=headers,
                timeout=10,
            )
            resp.raise_for_status()
            results = resp.json().get("results", {})
            songs = results.get("songs", [{}])[0].get("data", [])
            for song in songs:
                tracks.append(self._normalize(song))
            time.sleep(0.2)
        except Exception as exc:
            logger.error("AppleMusicCollector.fetch_trending failed: %s", exc)
        return tracks

    def search(
        self, query: str, storefront: str = "us", limit: int = 20
    ) -> list[dict[str, Any]]:
        """Search the Apple Music catalog for *query*.

        Args:
            query: Free-text search string.
            storefront: Two-letter country code.
            limit: Maximum results.

        Returns:
            List of partial Track dicts.
        """
        headers = self._headers()
        if not headers:
            return []

        limit = min(limit, 25)
        tracks: list[dict[str, Any]] = []
        try:
            resp = self._session.get(
                f"{_API_BASE}/catalog/{storefront}/search",
                params={"term": query, "types": "songs", "limit": limit},
                headers=headers,
                timeout=10,
            )
            resp.raise_for_status()
            songs = (
                resp.json()
                .get("results", {})
                .get("songs", {})
                .get("data", [])
            )
            for song in songs:
                tracks.append(self._normalize(song))
        except Exception as exc:
            logger.error("AppleMusicCollector.search failed: %s", exc)
        return tracks

    # ── Internal helpers ──────────────────────────────────────────────────

    @staticmethod
    def _normalize(raw: dict[str, Any]) -> dict[str, Any]:
        """Convert a raw Apple Music song resource to a partial Track dict."""
        attrs = raw.get("attributes", {})
        return {
            "title": attrs.get("name", ""),
            "artist": attrs.get("artistName", ""),
            "album": attrs.get("albumName"),
            "isrc": attrs.get("isrc"),
            "platform_ids": {
                "spotify_id": None,
                "youtube_id": None,
                "apple_music_id": raw.get("id"),
                "deezer_id": None,
                "tiktok_sound_id": None,
            },
            "metrics": {
                "apple_music_plays": None,  # not available via catalog API
                "tiktok_mentions": None,
                "reels_usage": None,
                "twitter_mentions": None,
                "spotify_streams": None,
                "youtube_views": None,
                "deezer_fans": None,
            },
        }

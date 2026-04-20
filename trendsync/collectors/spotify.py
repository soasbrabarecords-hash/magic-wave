"""
Spotify Collector
==================
Wraps the ``spotipy`` library to fetch trending tracks and playlist data.

Endpoints used:
- ``GET /browse/featured-playlists`` — curated featured playlists
- ``GET /playlists/{id}/tracks`` — track listing for a playlist
- ``GET /search`` — keyword-based track search
- ``GET /tracks/{id}`` — full track metadata

Prerequisites:
    Set the following env vars (see .env.example):
    - SPOTIFY_CLIENT_ID
    - SPOTIFY_CLIENT_SECRET
    - SPOTIFY_REDIRECT_URI
    - SPOTIFY_REFRESH_TOKEN  (optional; required for playlist write operations)
"""

from __future__ import annotations

import logging
import time
from typing import Any

import spotipy
from spotipy.oauth2 import SpotifyClientCredentials, SpotifyOAuth

from trendsync.config.settings_manager import Settings

logger = logging.getLogger(__name__)


class SpotifyCollector:
    """Fetch trending tracks and search results from Spotify."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or Settings()
        self._client = self._build_client()

    # ── Client factory ────────────────────────────────────────────────────

    def _build_client(self) -> spotipy.Spotify:
        """Build a Spotify client.

        Uses OAuth if a refresh token is available (needed for user-scoped
        operations), otherwise falls back to Client Credentials flow.
        """
        s = self._settings
        if s.spotify_refresh_token:
            auth_manager = SpotifyOAuth(
                client_id=s.spotify_client_id,
                client_secret=s.spotify_client_secret,
                redirect_uri=s.spotify_redirect_uri,
                scope="playlist-modify-public playlist-modify-private",
            )
        else:
            auth_manager = SpotifyClientCredentials(
                client_id=s.spotify_client_id,
                client_secret=s.spotify_client_secret,
            )
        return spotipy.Spotify(auth_manager=auth_manager, retries=3, backoff_factor=0.5)

    # ── Public API ────────────────────────────────────────────────────────

    def fetch_trending(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return trending tracks extracted from Spotify featured playlists.

        Args:
            limit: Maximum number of tracks to return (capped at 50).

        Returns:
            List of partial Track dicts.
        """
        limit = min(limit, 50)
        tracks: list[dict[str, Any]] = []

        try:
            featured = self._client.featured_playlists(limit=5)
            playlists = featured.get("playlists", {}).get("items", [])

            for playlist in playlists:
                if len(tracks) >= limit:
                    break
                pid = playlist.get("id")
                if not pid:
                    continue
                items = self._client.playlist_tracks(pid, limit=10).get("items", [])
                for item in items:
                    if len(tracks) >= limit:
                        break
                    track = item.get("track")
                    if track:
                        tracks.append(self._normalize(track))
                time.sleep(0.1)  # light rate-limit guard

        except Exception as exc:
            logger.error("SpotifyCollector.fetch_trending failed: %s", exc)

        return tracks

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Search Spotify for tracks matching *query*.

        Args:
            query: Free-text search string.
            limit: Maximum results (max 50).

        Returns:
            List of partial Track dicts.
        """
        limit = min(limit, 50)
        tracks: list[dict[str, Any]] = []
        try:
            result = self._client.search(q=query, type="track", limit=limit)
            for track in result.get("tracks", {}).get("items", []):
                tracks.append(self._normalize(track))
        except Exception as exc:
            logger.error("SpotifyCollector.search failed: %s", exc)
        return tracks

    # ── Internal helpers ──────────────────────────────────────────────────

    @staticmethod
    def _normalize(raw: dict[str, Any]) -> dict[str, Any]:
        """Convert a raw Spotify track object to a partial Track dict."""
        artists = raw.get("artists") or []
        artist_name = artists[0].get("name", "") if artists else ""
        album = raw.get("album") or {}
        external_ids = raw.get("external_ids") or {}

        return {
            "title": raw.get("name", ""),
            "artist": artist_name,
            "album": album.get("name"),
            "isrc": external_ids.get("isrc"),
            "platform_ids": {
                "spotify_id": raw.get("id"),
                "youtube_id": None,
                "apple_music_id": None,
                "deezer_id": None,
                "tiktok_sound_id": None,
            },
            "metrics": {
                "spotify_streams": raw.get("popularity"),  # proxy only
                "tiktok_mentions": None,
                "reels_usage": None,
                "twitter_mentions": None,
                "youtube_views": None,
                "deezer_fans": None,
                "apple_music_plays": None,
            },
        }

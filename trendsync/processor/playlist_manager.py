"""
Playlist Manager
=================
Manages Spotify playlists: updates track order, removes declining tracks,
and suggests playlist titles based on trending keywords.

Dependencies:
    - spotipy (authenticated with user OAuth — needs playlist-modify-* scopes)
"""

from __future__ import annotations

import logging
import time
from typing import Any

import spotipy
from spotipy.oauth2 import SpotifyOAuth

from trendsync.config.settings_manager import Settings

logger = logging.getLogger(__name__)

_BATCH_SIZE = 100  # Spotify API max items per request


class PlaylistManager:
    """Manage Spotify playlists using ranked track data.

    Args:
        settings: :class:`~trendsync.config.settings_manager.Settings` instance.
                  Created automatically if not provided.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or Settings()
        self._client = self._build_client()

    # ── Client factory ────────────────────────────────────────────────────

    def _build_client(self) -> spotipy.Spotify:
        s = self._settings
        auth_manager = SpotifyOAuth(
            client_id=s.spotify_client_id,
            client_secret=s.spotify_client_secret,
            redirect_uri=s.spotify_redirect_uri,
            scope="playlist-modify-public playlist-modify-private",
        )
        return spotipy.Spotify(auth_manager=auth_manager, retries=3, backoff_factor=0.5)

    # ── Public API ────────────────────────────────────────────────────────

    def update_playlist(
        self, playlist_id: str, ranked_tracks: list[dict[str, Any]]
    ) -> None:
        """Replace the contents of a Spotify playlist with *ranked_tracks*.

        The playlist is completely replaced so the order exactly matches the
        ranking.  Only tracks that have a ``spotify_id`` are included.

        Args:
            playlist_id: Spotify playlist ID or URI.
            ranked_tracks: Ordered list of Track dicts (highest score first).
        """
        spotify_ids = [
            t["platform_ids"]["spotify_id"]
            for t in ranked_tracks
            if t.get("platform_ids", {}).get("spotify_id")
        ]

        if not spotify_ids:
            logger.warning("update_playlist: no Spotify IDs in ranked_tracks — nothing to do.")
            return

        uris = [f"spotify:track:{sid}" for sid in spotify_ids]

        try:
            # Replace all tracks (first batch replaces, subsequent batches add)
            self._client.playlist_replace_items(playlist_id, uris[:_BATCH_SIZE])
            for i in range(_BATCH_SIZE, len(uris), _BATCH_SIZE):
                batch = uris[i : i + _BATCH_SIZE]
                self._client.playlist_add_items(playlist_id, batch)
                time.sleep(0.2)
            logger.info(
                "Updated playlist %s with %d tracks.", playlist_id, len(uris)
            )
        except Exception as exc:
            logger.error("update_playlist failed for %s: %s", playlist_id, exc)
            raise

    def remove_declining(
        self,
        playlist_id: str,
        threshold: float,
    ) -> int:
        """Remove tracks from a playlist whose Spotify popularity is below *threshold*.

        Because TrendSync's ``trend_score`` values are not stored back to Spotify,
        this method uses Spotify's built-in popularity field (0–100) as a proxy.
        Tracks whose popularity falls below *threshold* (on the 0–100 scale) are
        removed.  Pass a *threshold* in the same 0–100 range.

        Args:
            playlist_id: Spotify playlist ID or URI.
            threshold: Minimum Spotify popularity (0–100); tracks below this
                are removed.

        Returns:
            Number of tracks removed.
        """
        removed = 0
        try:
            items = self._get_all_playlist_tracks(playlist_id)
            to_remove = []
            for item in items:
                track = item.get("track") or {}
                # trend_score is stored in our system, not on Spotify.
                # If the caller passes pre-scored tracks, match by spotify id.
                # Here we remove tracks whose popularity proxy (0-100) is low.
                popularity = track.get("popularity", 100)
                if popularity < threshold:
                    track_id = track.get("id")
                    if track_id:
                        to_remove.append({"uri": f"spotify:track:{track_id}"})

            for i in range(0, len(to_remove), _BATCH_SIZE):
                batch = to_remove[i : i + _BATCH_SIZE]
                self._client.playlist_remove_all_occurrences_of_items(
                    playlist_id, [item["uri"] for item in batch]
                )
                removed += len(batch)
                time.sleep(0.2)

            if removed:
                logger.info(
                    "Removed %d declining track(s) from playlist %s.", removed, playlist_id
                )
        except Exception as exc:
            logger.error("remove_declining failed for %s: %s", playlist_id, exc)
            raise
        return removed

    @staticmethod
    def suggest_title(keywords: list[str]) -> str:
        """Suggest a playlist title based on trending keywords.

        Args:
            keywords: List of trending words / phrases.

        Returns:
            A generated playlist title string.
        """
        if not keywords:
            return "TrendSync Playlist"

        # Pick the top 3 keywords and build a punchy title
        top = [kw.strip().title() for kw in keywords[:3]]
        if len(top) == 1:
            return f"{top[0]} Vibes 🔥"
        if len(top) == 2:
            return f"{top[0]} × {top[1]}"
        return f"{top[0]}, {top[1]} & {top[2]}"

    # ── Internal helpers ──────────────────────────────────────────────────

    def _get_all_playlist_tracks(self, playlist_id: str) -> list[dict[str, Any]]:
        """Paginate through a playlist and return all track items."""
        items: list[dict[str, Any]] = []
        offset = 0
        while True:
            result = self._client.playlist_tracks(
                playlist_id, limit=_BATCH_SIZE, offset=offset
            )
            page_items = result.get("items", [])
            items.extend(page_items)
            if result.get("next") is None:
                break
            offset += _BATCH_SIZE
            time.sleep(0.1)
        return items

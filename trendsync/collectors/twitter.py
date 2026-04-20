"""
Twitter / X Collector
======================
Uses ``tweepy`` to search for track mentions on Twitter/X.

Endpoints used:
- ``GET /2/tweets/search/recent`` — recent tweet search (last 7 days)
  via the Twitter API v2 Academic/Basic access

Prerequisites:
    Set the following env vars (see .env.example):
    - TWITTER_BEARER_TOKEN  (required — enables app-only auth for search)
    - TWITTER_API_KEY (optional — needed for user-context actions)
    - TWITTER_API_SECRET
    - TWITTER_ACCESS_TOKEN
    - TWITTER_ACCESS_TOKEN_SECRET
"""

from __future__ import annotations

import logging
from typing import Any

import tweepy

from trendsync.config.settings_manager import Settings

logger = logging.getLogger(__name__)

_DEFAULT_QUERY_SUFFIX = " lang:en -is:retweet"


class TwitterCollector:
    """Count Twitter/X mentions for tracks and identify trending songs."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or Settings()
        self._client = self._build_client()

    # ── Client factory ────────────────────────────────────────────────────

    def _build_client(self) -> tweepy.Client | None:
        token = self._settings.twitter_bearer_token
        if not token:
            logger.warning("TWITTER_BEARER_TOKEN not set — Twitter collector disabled.")
            return None
        return tweepy.Client(bearer_token=token, wait_on_rate_limit=True)

    # ── Public API ────────────────────────────────────────────────────────

    def fetch_trending(self, limit: int = 20) -> list[dict[str, Any]]:
        """Return recent music-related tweets as partial Track dicts.

        Searches for tweets with common music hashtags and extracts track
        references where possible.

        Args:
            limit: Maximum number of items to return.

        Returns:
            List of partial Track dicts with ``twitter_mentions`` populated.
        """
        return self.search("music trending song", limit=limit)

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Search recent tweets for *query* and return mention counts.

        Args:
            query: Free-text search query.
            limit: Maximum number of unique tracks to surface.

        Returns:
            List of partial Track dicts.
        """
        if not self._client:
            return []

        tracks: list[dict[str, Any]] = []
        full_query = query + _DEFAULT_QUERY_SUFFIX
        try:
            response = self._client.search_recent_tweets(
                query=full_query,
                max_results=min(limit * 2, 100),
                tweet_fields=["text", "created_at", "public_metrics"],
            )
            tweets = response.data or []
            # Group by unique tweet text prefix (naïve deduplication)
            seen: set[str] = set()
            for tweet in tweets[:limit]:
                text = tweet.text
                key = text[:40].lower()
                if key in seen:
                    continue
                seen.add(key)
                metrics = tweet.public_metrics or {}
                tracks.append({
                    "title": text[:100],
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
                        "twitter_mentions": metrics.get("retweet_count", 0)
                        + metrics.get("like_count", 0),
                        "tiktok_mentions": None,
                        "reels_usage": None,
                        "spotify_streams": None,
                        "youtube_views": None,
                        "deezer_fans": None,
                        "apple_music_plays": None,
                    },
                })
        except Exception as exc:
            logger.error("TwitterCollector.search failed: %s", exc)
        return tracks

    def get_mention_count(self, title: str, artist: str) -> int:
        """Return approximate Twitter mention count for a track.

        Args:
            title: Track title.
            artist: Artist name.

        Returns:
            Integer mention count (0 if unavailable).
        """
        if not self._client:
            return 0
        query = f'"{title}" "{artist}"' + _DEFAULT_QUERY_SUFFIX
        try:
            resp = self._client.get_recent_tweets_count(
                query=query, granularity="day"
            )
            counts = resp.data or []
            return sum(c.tweet_count for c in counts)
        except Exception as exc:
            logger.warning("get_mention_count failed for '%s - %s': %s", title, artist, exc)
            return 0

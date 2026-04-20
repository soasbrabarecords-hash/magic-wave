"""
TrendSync Curator — Settings Manager
=====================================
Loads API credentials from a .env file (or environment variables) using
python-dotenv and exposes them through the ``Settings`` singleton.

Usage::

    from trendsync.config.settings_manager import Settings

    settings = Settings()
    print(settings.spotify_client_id)
    print(settings.sanitized())   # safe dict for logging/debug
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# Load .env from the project root (two levels up from this file).
_ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(_ROOT / ".env", override=False)


class Settings:
    """Central configuration class for all API keys and tokens.

    Environment variables are read once at instantiation time.
    Raises :class:`EnvironmentError` if any *required* key is missing.
    """

    # Keys that must exist before the application can do anything useful.
    REQUIRED_KEYS: tuple[str, ...] = (
        "SPOTIFY_CLIENT_ID",
        "SPOTIFY_CLIENT_SECRET",
    )

    def __init__(self) -> None:
        self._validate()

    # ── Internal helpers ──────────────────────────────────────────────────

    @staticmethod
    def _get(key: str, default: str | None = None) -> str | None:
        return os.environ.get(key, default)

    def _validate(self) -> None:
        missing = [k for k in self.REQUIRED_KEYS if not os.environ.get(k)]
        if missing:
            raise EnvironmentError(
                f"Missing required environment variable(s): {', '.join(missing)}. "
                "Copy .env.example to .env and fill in the values."
            )

    # ── Spotify ───────────────────────────────────────────────────────────

    @property
    def spotify_client_id(self) -> str:
        return os.environ["SPOTIFY_CLIENT_ID"]

    @property
    def spotify_client_secret(self) -> str:
        return os.environ["SPOTIFY_CLIENT_SECRET"]

    @property
    def spotify_redirect_uri(self) -> str:
        return self._get("SPOTIFY_REDIRECT_URI", "http://localhost:8888/callback")

    @property
    def spotify_refresh_token(self) -> str | None:
        return self._get("SPOTIFY_REFRESH_TOKEN")

    # ── YouTube ───────────────────────────────────────────────────────────

    @property
    def youtube_api_key(self) -> str | None:
        return self._get("YOUTUBE_API_KEY")

    # ── TikTok ────────────────────────────────────────────────────────────

    @property
    def tiktok_client_key(self) -> str | None:
        return self._get("TIKTOK_CLIENT_KEY")

    @property
    def tiktok_client_secret(self) -> str | None:
        return self._get("TIKTOK_CLIENT_SECRET")

    @property
    def tiktok_access_token(self) -> str | None:
        return self._get("TIKTOK_ACCESS_TOKEN")

    # ── Instagram / Reels ─────────────────────────────────────────────────

    @property
    def instagram_access_token(self) -> str | None:
        return self._get("INSTAGRAM_ACCESS_TOKEN")

    # ── Twitter / X ───────────────────────────────────────────────────────

    @property
    def twitter_bearer_token(self) -> str | None:
        return self._get("TWITTER_BEARER_TOKEN")

    @property
    def twitter_api_key(self) -> str | None:
        return self._get("TWITTER_API_KEY")

    @property
    def twitter_api_secret(self) -> str | None:
        return self._get("TWITTER_API_SECRET")

    @property
    def twitter_access_token(self) -> str | None:
        return self._get("TWITTER_ACCESS_TOKEN")

    @property
    def twitter_access_token_secret(self) -> str | None:
        return self._get("TWITTER_ACCESS_TOKEN_SECRET")

    # ── Deezer ────────────────────────────────────────────────────────────

    @property
    def deezer_app_id(self) -> str | None:
        return self._get("DEEZER_APP_ID")

    @property
    def deezer_secret(self) -> str | None:
        return self._get("DEEZER_SECRET")

    @property
    def deezer_access_token(self) -> str | None:
        return self._get("DEEZER_ACCESS_TOKEN")

    # ── Apple Music ───────────────────────────────────────────────────────

    @property
    def apple_music_key_id(self) -> str | None:
        return self._get("APPLE_MUSIC_KEY_ID")

    @property
    def apple_music_team_id(self) -> str | None:
        return self._get("APPLE_MUSIC_TEAM_ID")

    @property
    def apple_music_private_key_path(self) -> str | None:
        return self._get("APPLE_MUSIC_PRIVATE_KEY_PATH")

    # ── Ranking weights (optional overrides) ──────────────────────────────

    @property
    def weight_tiktok(self) -> float:
        return float(self._get("WEIGHT_TIKTOK", "2.0"))

    @property
    def weight_reels(self) -> float:
        return float(self._get("WEIGHT_REELS", "1.0"))

    @property
    def weight_twitter(self) -> float:
        return float(self._get("WEIGHT_TWITTER", "1.0"))

    @property
    def weight_spotify(self) -> float:
        return float(self._get("WEIGHT_SPOTIFY", "1.5"))

    @property
    def weight_youtube(self) -> float:
        return float(self._get("WEIGHT_YOUTUBE", "1.5"))

    @property
    def weight_deezer(self) -> float:
        return float(self._get("WEIGHT_DEEZER", "1.0"))

    @property
    def weight_apple_music(self) -> float:
        return float(self._get("WEIGHT_APPLE_MUSIC", "1.0"))

    # ── Utility ───────────────────────────────────────────────────────────

    def sanitized(self) -> dict[str, Any]:
        """Return a safe dictionary for logging / debugging.

        Secret values are redacted; non-secret configuration values are
        included so you can verify which keys are *present* without
        exposing the actual credentials.
        """
        _REDACTED = "***REDACTED***"
        return {
            "spotify_client_id": self.spotify_client_id[:6] + "..." if self.spotify_client_id else None,
            "spotify_client_secret": _REDACTED,
            "spotify_redirect_uri": self.spotify_redirect_uri,
            "spotify_refresh_token": _REDACTED if self.spotify_refresh_token else None,
            "youtube_api_key": _REDACTED if self.youtube_api_key else None,
            "tiktok_client_key": _REDACTED if self.tiktok_client_key else None,
            "tiktok_client_secret": _REDACTED,
            "tiktok_access_token": _REDACTED if self.tiktok_access_token else None,
            "instagram_access_token": _REDACTED if self.instagram_access_token else None,
            "twitter_bearer_token": _REDACTED if self.twitter_bearer_token else None,
            "twitter_api_key": _REDACTED if self.twitter_api_key else None,
            "deezer_app_id": self.deezer_app_id,
            "deezer_access_token": _REDACTED if self.deezer_access_token else None,
            "apple_music_key_id": self.apple_music_key_id,
            "apple_music_team_id": self.apple_music_team_id,
            "apple_music_private_key_path": self.apple_music_private_key_path,
            "weights": {
                "tiktok": self.weight_tiktok,
                "reels": self.weight_reels,
                "twitter": self.weight_twitter,
                "spotify": self.weight_spotify,
                "youtube": self.weight_youtube,
                "deezer": self.weight_deezer,
                "apple_music": self.weight_apple_music,
            },
        }

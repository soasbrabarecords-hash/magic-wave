"""
Normalizer
===========
Converts raw collector output from multiple platforms into a single,
validated ``Track`` object that conforms to ``schemas/track_schema.json``.

The normalizer:
1. Generates a ``universal_id`` from (title, artist) using SHA-256.
2. Merges ``platform_ids`` and ``metrics`` from multiple partial dicts that
   refer to the same track (matched by ISRC, then by universal_id).
3. Stamps ``last_updated`` with the current UTC time.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import jsonschema
    _HAS_JSONSCHEMA = True
except ImportError:
    _HAS_JSONSCHEMA = False

logger = logging.getLogger(__name__)

_SCHEMA_PATH = Path(__file__).resolve().parent.parent.parent / "schemas" / "track_schema.json"


def _load_schema() -> dict | None:
    try:
        return json.loads(_SCHEMA_PATH.read_text())
    except Exception as exc:
        logger.warning("Could not load track schema: %s", exc)
        return None


_TRACK_SCHEMA: dict | None = _load_schema()


def _make_universal_id(title: str, artist: str) -> str:
    """Return a SHA-256 hex digest for the (title, artist) pair (lower-cased)."""
    key = f"{title.lower().strip()}|{artist.lower().strip()}"
    return hashlib.sha256(key.encode()).hexdigest()


class Normalizer:
    """Merge and validate partial Track dicts from different collectors."""

    # ── Public API ────────────────────────────────────────────────────────

    def normalize(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Produce a complete Track dict from a single partial raw dict.

        Args:
            raw: Partial dict as returned by any collector.

        Returns:
            Complete Track dict (``universal_id`` and ``last_updated`` added).
        """
        title = raw.get("title", "")
        artist = raw.get("artist", "")

        track: dict[str, Any] = {
            "universal_id": _make_universal_id(title, artist),
            "title": title,
            "artist": artist,
            "album": raw.get("album"),
            "isrc": raw.get("isrc"),
            "platform_ids": _merge_dicts(
                _empty_platform_ids(), raw.get("platform_ids") or {}
            ),
            "metrics": _merge_dicts(
                _empty_metrics(), raw.get("metrics") or {}
            ),
            "trend_score": raw.get("trend_score"),
            "last_updated": _now_iso(),
        }
        self._validate(track)
        return track

    def merge(self, tracks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Merge a list of partial Track dicts, grouping by ISRC or universal_id.

        When two partial dicts refer to the same track (same ISRC or same
        ``universal_id``), their ``platform_ids`` and ``metrics`` are merged
        into a single Track with the most complete data available.

        Args:
            tracks: List of partial dicts (from one or more collectors).

        Returns:
            Deduplicated list of complete Track dicts.
        """
        by_isrc: dict[str, dict[str, Any]] = {}
        by_uid: dict[str, dict[str, Any]] = {}

        for raw in tracks:
            normalized = self.normalize(raw)
            isrc = normalized.get("isrc")
            uid = normalized["universal_id"]

            existing = by_isrc.get(isrc) if isrc else by_uid.get(uid)

            if existing is None:
                if isrc:
                    by_isrc[isrc] = normalized
                else:
                    by_uid[uid] = normalized
            else:
                # Merge platform_ids and metrics — prefer non-None values
                existing["platform_ids"] = _merge_dicts(
                    existing["platform_ids"], normalized["platform_ids"]
                )
                existing["metrics"] = _merge_numeric_dicts(
                    existing["metrics"], normalized["metrics"]
                )
                existing["last_updated"] = _now_iso()

        # Combine the two buckets
        result: list[dict[str, Any]] = list(by_isrc.values())
        isrc_uids = {v["universal_id"] for v in by_isrc.values()}
        for uid, track in by_uid.items():
            if uid not in isrc_uids:
                result.append(track)
        return result

    # ── Internal helpers ──────────────────────────────────────────────────

    @staticmethod
    def _validate(track: dict[str, Any]) -> None:
        if not _HAS_JSONSCHEMA or _TRACK_SCHEMA is None:
            return
        try:
            jsonschema.validate(instance=track, schema=_TRACK_SCHEMA)
        except jsonschema.ValidationError as exc:
            logger.warning("Track validation warning: %s", exc.message)


# ── Module-level helpers ──────────────────────────────────────────────────────

def _empty_platform_ids() -> dict[str, None]:
    return {
        "spotify_id": None,
        "youtube_id": None,
        "apple_music_id": None,
        "deezer_id": None,
        "tiktok_sound_id": None,
    }


def _empty_metrics() -> dict[str, None]:
    return {
        "tiktok_mentions": None,
        "reels_usage": None,
        "twitter_mentions": None,
        "spotify_streams": None,
        "youtube_views": None,
        "deezer_fans": None,
        "apple_music_plays": None,
    }


def _merge_dicts(base: dict, override: dict) -> dict:
    """Merge *override* into *base*, preferring non-None values in *override*."""
    result = {**base}
    for key, value in override.items():
        if value is not None:
            result[key] = value
    return result


def _merge_numeric_dicts(base: dict, override: dict) -> dict:
    """Merge metric dicts, summing integer values from both sources."""
    result = {**base}
    for key, value in override.items():
        if value is None:
            continue
        existing = result.get(key)
        if existing is None:
            result[key] = value
        elif isinstance(existing, int) and isinstance(value, int):
            result[key] = existing + value
        else:
            result[key] = value
    return result


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()

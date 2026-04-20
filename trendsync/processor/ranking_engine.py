"""
Ranking Engine
===============
Computes a composite ``trend_score`` for each Track by combining weighted
platform metrics, then returns tracks sorted by score (descending).

Default weights
---------------
+------------------+--------+
| Source           | Weight |
+==================+========+
| TikTok mentions  | 2.0x   |
| Spotify streams  | 1.5x   |
| YouTube views    | 1.5x   |
| Reels usage      | 1.0x   |
| Twitter mentions | 1.0x   |
| Deezer fans      | 1.0x   |
| Apple Music plays| 1.0x   |
+------------------+--------+

Cross-validation rule
---------------------
A track *must* have data from at least **2** consumption platforms
(Spotify, YouTube, Deezer, Apple Music) to be included in the final
ranked list.  Tracks that only appear on social/trend platforms are
filtered out.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

_DEFAULT_WEIGHTS: dict[str, float] = {
    "tiktok_mentions": 2.0,
    "reels_usage": 1.0,
    "twitter_mentions": 1.0,
    "spotify_streams": 1.5,
    "youtube_views": 1.5,
    "deezer_fans": 1.0,
    "apple_music_plays": 1.0,
}

# Metrics that come from consumption platforms (needed for cross-validation)
_CONSUMPTION_METRICS: tuple[str, ...] = (
    "spotify_streams",
    "youtube_views",
    "deezer_fans",
    "apple_music_plays",
)

_MIN_CONSUMPTION_PLATFORMS = 2


class RankingEngine:
    """Compute trend scores and rank tracks.

    Args:
        weights: Optional dict of ``metric_name -> weight`` overrides.
                 Keys not provided fall back to :data:`_DEFAULT_WEIGHTS`.
        min_consumption_platforms: Minimum number of consumption platforms
            a track must appear on to pass cross-validation.
    """

    def __init__(
        self,
        weights: dict[str, float] | None = None,
        min_consumption_platforms: int = _MIN_CONSUMPTION_PLATFORMS,
    ) -> None:
        self._weights: dict[str, float] = {**_DEFAULT_WEIGHTS, **(weights or {})}
        self._min_consumption = min_consumption_platforms

    # ── Public API ────────────────────────────────────────────────────────

    def calculate_trend_score(self, track: dict[str, Any]) -> float:
        """Compute a weighted trend score for a single track.

        Each metric value is normalised to a 0–100 scale (capped at 1 000 000
        raw units → 100 points) before weighting, so that all metrics
        contribute comparably regardless of their raw magnitude.

        Args:
            track: A complete Track dict (as produced by the Normalizer).

        Returns:
            Float score ≥ 0.
        """
        metrics: dict[str, Any] = track.get("metrics") or {}
        score = 0.0
        for metric, weight in self._weights.items():
            value = metrics.get(metric)
            if value is not None and isinstance(value, (int, float)):
                normalised = min(value / 10_000, 100.0)
                score += normalised * weight
        return round(score, 4)

    def passes_cross_validation(self, track: dict[str, Any]) -> bool:
        """Return True if the track has data from at least *min_consumption_platforms*.

        Args:
            track: A complete Track dict.

        Returns:
            Boolean.
        """
        metrics: dict[str, Any] = track.get("metrics") or {}
        count = sum(
            1
            for m in _CONSUMPTION_METRICS
            if metrics.get(m) is not None and metrics[m] > 0
        )
        return count >= self._min_consumption

    def rank_tracks(self, tracks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Score, filter, and sort a list of Track dicts.

        Steps:
        1. Compute ``trend_score`` for every track.
        2. Filter out tracks that fail cross-validation.
        3. Sort by ``trend_score`` descending.

        Args:
            tracks: List of complete Track dicts.

        Returns:
            Sorted list of Track dicts (all with ``trend_score`` populated).
        """
        scored: list[dict[str, Any]] = []
        for track in tracks:
            score = self.calculate_trend_score(track)
            track = {**track, "trend_score": score}
            scored.append(track)

        valid = [t for t in scored if self.passes_cross_validation(t)]
        invalid_count = len(scored) - len(valid)
        if invalid_count:
            logger.info(
                "RankingEngine: %d track(s) filtered out (cross-validation).",
                invalid_count,
            )

        return sorted(valid, key=lambda t: t.get("trend_score", 0.0), reverse=True)

    # ── Utility ───────────────────────────────────────────────────────────

    def update_weights(self, weights: dict[str, float]) -> None:
        """Update weight overrides at runtime.

        Args:
            weights: Dict of ``metric_name -> new_weight``.
        """
        for key, value in weights.items():
            if key not in _DEFAULT_WEIGHTS:
                logger.warning("Unknown metric key in weight update: '%s'", key)
            self._weights[key] = float(value)

    @property
    def current_weights(self) -> dict[str, float]:
        """Read-only view of the current weights."""
        return dict(self._weights)

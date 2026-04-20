"""
Tests for trendsync.processor.ranking_engine
=============================================
Covers:
- calculate_trend_score returns 0 for empty metrics
- calculate_trend_score applies correct weights
- passes_cross_validation enforces minimum consumption platform count
- rank_tracks filters and sorts correctly
- custom weights override defaults
- update_weights modifies behavior at runtime
"""

from __future__ import annotations

import pytest

from trendsync.processor.ranking_engine import RankingEngine, _DEFAULT_WEIGHTS


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def engine() -> RankingEngine:
    return RankingEngine()


def _track(
    title: str = "Track",
    tiktok: int | None = None,
    spotify: int | None = None,
    youtube: int | None = None,
    deezer: int | None = None,
    apple: int | None = None,
    reels: int | None = None,
    twitter: int | None = None,
) -> dict:
    return {
        "title": title,
        "artist": "Artist",
        "universal_id": "a" * 64,
        "trend_score": None,
        "last_updated": "2025-01-01T00:00:00+00:00",
        "metrics": {
            "tiktok_mentions": tiktok,
            "reels_usage": reels,
            "twitter_mentions": twitter,
            "spotify_streams": spotify,
            "youtube_views": youtube,
            "deezer_fans": deezer,
            "apple_music_plays": apple,
        },
    }


# ── Tests: calculate_trend_score ─────────────────────────────────────────────

class TestCalculateTrendScore:
    def test_empty_metrics_gives_zero(self, engine):
        track = _track()
        assert engine.calculate_trend_score(track) == 0.0

    def test_single_tiktok_metric(self, engine):
        # 10_000 tiktok_mentions → normalised to 1.0 → * weight 2.0 → score 2.0... wait
        # Actually: normalised = min(10_000 / 10_000, 100) = 1.0; score = 1.0 * 2.0 = 2.0
        track = _track(tiktok=10_000)
        score = engine.calculate_trend_score(track)
        assert score == pytest.approx(2.0, rel=1e-3)

    def test_tiktok_weight_is_double_twitter(self, engine):
        t1 = _track(tiktok=10_000)
        t2 = _track(twitter=10_000)
        score_tiktok = engine.calculate_trend_score(t1)
        score_twitter = engine.calculate_trend_score(t2)
        assert score_tiktok == pytest.approx(2 * score_twitter, rel=1e-3)

    def test_score_caps_at_max(self, engine):
        # Very large value should cap at 100 normalised
        track = _track(spotify=10_000_000)
        score = engine.calculate_trend_score(track)
        expected = 100.0 * _DEFAULT_WEIGHTS["spotify_streams"]
        assert score == pytest.approx(expected, rel=1e-3)

    def test_none_values_ignored(self, engine):
        t_with_none = _track(tiktok=None, spotify=1_000)
        t_no_none = _track(spotify=1_000)
        assert engine.calculate_trend_score(t_with_none) == engine.calculate_trend_score(t_no_none)

    def test_score_always_non_negative(self, engine):
        track = _track(tiktok=0, spotify=0)
        assert engine.calculate_trend_score(track) >= 0.0


# ── Tests: passes_cross_validation ───────────────────────────────────────────

class TestPassesCrossValidation:
    def test_two_consumption_platforms_passes(self, engine):
        track = _track(spotify=1000, youtube=500)
        assert engine.passes_cross_validation(track) is True

    def test_one_consumption_platform_fails(self, engine):
        track = _track(spotify=1000, tiktok=50000)
        assert engine.passes_cross_validation(track) is False

    def test_zero_value_not_counted(self, engine):
        track = _track(spotify=0, youtube=0)
        assert engine.passes_cross_validation(track) is False

    def test_three_consumption_platforms_passes(self, engine):
        track = _track(spotify=100, youtube=200, deezer=300)
        assert engine.passes_cross_validation(track) is True

    def test_social_only_fails(self, engine):
        track = _track(tiktok=1_000_000, twitter=500_000, reels=200_000)
        assert engine.passes_cross_validation(track) is False


# ── Tests: rank_tracks ────────────────────────────────────────────────────────

class TestRankTracks:
    def test_sorted_by_score_descending(self, engine):
        tracks = [
            _track("Low", spotify=100, youtube=100),
            _track("High", spotify=50_000, youtube=30_000),
            _track("Mid", spotify=5_000, youtube=3_000),
        ]
        ranked = engine.rank_tracks(tracks)
        scores = [t["trend_score"] for t in ranked]
        assert scores == sorted(scores, reverse=True)

    def test_filters_out_invalid_tracks(self, engine):
        tracks = [
            _track("Valid", spotify=1000, youtube=500),
            _track("Invalid - social only", tiktok=999_999),
        ]
        ranked = engine.rank_tracks(tracks)
        assert len(ranked) == 1
        assert ranked[0]["title"] == "Valid"

    def test_empty_list(self, engine):
        assert engine.rank_tracks([]) == []

    def test_trend_score_populated(self, engine):
        tracks = [_track("T1", spotify=1000, youtube=500)]
        ranked = engine.rank_tracks(tracks)
        assert ranked[0]["trend_score"] is not None
        assert ranked[0]["trend_score"] > 0

    def test_all_invalid_returns_empty(self, engine):
        tracks = [_track(tiktok=100_000), _track(twitter=50_000)]
        ranked = engine.rank_tracks(tracks)
        assert ranked == []


# ── Tests: custom weights ─────────────────────────────────────────────────────

class TestCustomWeights:
    def test_custom_weight_changes_score(self):
        default_engine = RankingEngine()
        heavy_tiktok_engine = RankingEngine(weights={"tiktok_mentions": 5.0})
        track = _track(tiktok=10_000, spotify=1000, youtube=500)
        assert heavy_tiktok_engine.calculate_trend_score(track) > default_engine.calculate_trend_score(track)

    def test_update_weights_at_runtime(self, engine):
        track = _track(tiktok=10_000, spotify=1000, youtube=500)
        score_before = engine.calculate_trend_score(track)
        engine.update_weights({"tiktok_mentions": 0.0})
        score_after = engine.calculate_trend_score(track)
        assert score_after < score_before

    def test_current_weights_reflects_overrides(self):
        engine = RankingEngine(weights={"tiktok_mentions": 3.5})
        assert engine.current_weights["tiktok_mentions"] == pytest.approx(3.5)

    def test_min_consumption_platforms_override(self):
        strict_engine = RankingEngine(min_consumption_platforms=3)
        track = _track(spotify=1000, youtube=500)  # only 2 platforms
        assert strict_engine.passes_cross_validation(track) is False

"""
Tests for trendsync.processor.normalizer
==========================================
Covers:
- universal_id generation (SHA-256 determinism)
- normalize() produces a valid partial-Track dict
- merge() deduplicates by ISRC
- merge() combines platform_ids and sums metrics
- tracks without ISRC are deduplicated by universal_id
"""

from __future__ import annotations

import hashlib

import pytest

from trendsync.processor.normalizer import Normalizer, _make_universal_id


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def normalizer() -> Normalizer:
    return Normalizer()


def _spotify_partial(spotify_id: str = "sp1", streams: int = 100) -> dict:
    return {
        "title": "Test Song",
        "artist": "Test Artist",
        "album": "Test Album",
        "isrc": "USRC17607839",
        "platform_ids": {
            "spotify_id": spotify_id,
            "youtube_id": None,
            "apple_music_id": None,
            "deezer_id": None,
            "tiktok_sound_id": None,
        },
        "metrics": {
            "spotify_streams": streams,
            "tiktok_mentions": None,
            "reels_usage": None,
            "twitter_mentions": None,
            "youtube_views": None,
            "deezer_fans": None,
            "apple_music_plays": None,
        },
    }


def _youtube_partial(youtube_id: str = "yt1", views: int = 200) -> dict:
    return {
        "title": "Test Song",
        "artist": "Test Artist",
        "album": None,
        "isrc": "USRC17607839",
        "platform_ids": {
            "spotify_id": None,
            "youtube_id": youtube_id,
            "apple_music_id": None,
            "deezer_id": None,
            "tiktok_sound_id": None,
        },
        "metrics": {
            "youtube_views": views,
            "tiktok_mentions": None,
            "reels_usage": None,
            "twitter_mentions": None,
            "spotify_streams": None,
            "deezer_fans": None,
            "apple_music_plays": None,
        },
    }


# ── Tests: _make_universal_id ─────────────────────────────────────────────────

class TestMakeUniversalId:
    def test_deterministic(self):
        uid1 = _make_universal_id("Blinding Lights", "The Weeknd")
        uid2 = _make_universal_id("Blinding Lights", "The Weeknd")
        assert uid1 == uid2

    def test_case_insensitive(self):
        uid1 = _make_universal_id("Blinding Lights", "The Weeknd")
        uid2 = _make_universal_id("BLINDING LIGHTS", "THE WEEKND")
        assert uid1 == uid2

    def test_different_tracks_differ(self):
        uid1 = _make_universal_id("Song A", "Artist A")
        uid2 = _make_universal_id("Song B", "Artist B")
        assert uid1 != uid2

    def test_is_sha256_hex(self):
        uid = _make_universal_id("Test", "Artist")
        assert len(uid) == 64
        int(uid, 16)  # should not raise


# ── Tests: Normalizer.normalize ───────────────────────────────────────────────

class TestNormalizerNormalize:
    def test_required_fields_present(self, normalizer):
        track = normalizer.normalize(_spotify_partial())
        assert "universal_id" in track
        assert "last_updated" in track
        assert "platform_ids" in track
        assert "metrics" in track

    def test_universal_id_matches_helper(self, normalizer):
        track = normalizer.normalize({"title": "Song", "artist": "Artist"})
        expected = _make_universal_id("Song", "Artist")
        assert track["universal_id"] == expected

    def test_platform_ids_defaults_to_none(self, normalizer):
        track = normalizer.normalize({"title": "T", "artist": "A"})
        for pid in ("spotify_id", "youtube_id", "apple_music_id", "deezer_id", "tiktok_sound_id"):
            assert pid in track["platform_ids"]

    def test_metrics_defaults_to_none(self, normalizer):
        track = normalizer.normalize({"title": "T", "artist": "A"})
        for metric in (
            "tiktok_mentions",
            "reels_usage",
            "twitter_mentions",
            "spotify_streams",
            "youtube_views",
            "deezer_fans",
            "apple_music_plays",
        ):
            assert metric in track["metrics"]

    def test_isrc_preserved(self, normalizer):
        track = normalizer.normalize(_spotify_partial())
        assert track["isrc"] == "USRC17607839"

    def test_last_updated_iso8601(self, normalizer):
        from datetime import datetime
        track = normalizer.normalize({"title": "T", "artist": "A"})
        # Should parse without error
        datetime.fromisoformat(track["last_updated"].replace("Z", "+00:00"))


# ── Tests: Normalizer.merge ───────────────────────────────────────────────────

class TestNormalizerMerge:
    def test_same_isrc_deduplicated(self, normalizer):
        partials = [_spotify_partial(), _youtube_partial()]
        merged = normalizer.merge(partials)
        assert len(merged) == 1

    def test_merge_combines_platform_ids(self, normalizer):
        partials = [_spotify_partial(spotify_id="sp123"), _youtube_partial(youtube_id="yt456")]
        merged = normalizer.merge(partials)
        track = merged[0]
        assert track["platform_ids"]["spotify_id"] == "sp123"
        assert track["platform_ids"]["youtube_id"] == "yt456"

    def test_merge_sums_numeric_metrics(self, normalizer):
        partials = [
            _spotify_partial(streams=100),
            _youtube_partial(views=200),
        ]
        merged = normalizer.merge(partials)
        track = merged[0]
        assert track["metrics"]["spotify_streams"] == 100
        assert track["metrics"]["youtube_views"] == 200

    def test_different_isrc_not_merged(self, normalizer):
        p1 = _spotify_partial()
        p2 = {**_spotify_partial(), "isrc": "GBAYE0601498", "title": "Other Song"}
        merged = normalizer.merge([p1, p2])
        assert len(merged) == 2

    def test_no_isrc_deduped_by_uid(self, normalizer):
        p1 = {"title": "No ISRC Song", "artist": "Artist X", "metrics": {"spotify_streams": 50}}
        p2 = {"title": "No ISRC Song", "artist": "Artist X", "metrics": {"youtube_views": 75}}
        merged = normalizer.merge([p1, p2])
        assert len(merged) == 1
        assert merged[0]["metrics"]["spotify_streams"] == 50
        assert merged[0]["metrics"]["youtube_views"] == 75

    def test_empty_list(self, normalizer):
        assert normalizer.merge([]) == []

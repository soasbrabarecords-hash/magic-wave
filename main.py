"""
TrendSync Curator — Main Update Script
=======================================
Entry point for the automated playlist refresh pipeline.

Usage::

    python main.py

The script:
1. Loads API credentials from environment / .env
2. Collects trending tracks from all configured sources
3. Normalizes and deduplicates tracks
4. Ranks tracks using the configured weights
5. Updates the target Spotify playlist (unless DRY_RUN=true)

Set the environment variable ``DRY_RUN=true`` to run all steps except the
final Spotify playlist update (useful for testing in CI).

Environment Variables
---------------------
See ``.env.example`` for the full list of required variables.
Set ``TARGET_PLAYLIST_ID`` to the Spotify playlist ID you want to keep updated.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

# Ensure project root is importable when run directly
_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from dotenv import load_dotenv

load_dotenv(_ROOT / ".env", override=False)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("trendsync.main")


def main() -> None:
    dry_run = os.environ.get("DRY_RUN", "false").lower() in ("1", "true", "yes")
    playlist_id = os.environ.get("TARGET_PLAYLIST_ID", "")

    logger.info("TrendSync Curator starting (dry_run=%s)", dry_run)

    # ── 1. Load settings ──────────────────────────────────────────────────
    try:
        from trendsync.config.settings_manager import Settings
        settings = Settings()
        logger.info("Settings loaded. Config: %s", settings.sanitized())
    except EnvironmentError as exc:
        logger.error("Configuration error: %s", exc)
        sys.exit(1)

    # ── 2. Collect trending data ──────────────────────────────────────────
    raw_tracks: list[dict] = []

    collectors = [
        ("Spotify", "trendsync.collectors.spotify", "SpotifyCollector"),
        ("YouTube", "trendsync.collectors.youtube", "YouTubeCollector"),
        ("TikTok", "trendsync.collectors.tiktok", "TikTokCollector"),
        ("Deezer", "trendsync.collectors.deezer", "DeezerCollector"),
        ("Twitter", "trendsync.collectors.twitter", "TwitterCollector"),
        ("Apple Music", "trendsync.collectors.apple_music", "AppleMusicCollector"),
    ]

    for name, module_path, class_name in collectors:
        try:
            import importlib
            module = importlib.import_module(module_path)
            cls = getattr(module, class_name)
            collector = cls(settings)
            tracks = collector.fetch_trending(limit=50)
            raw_tracks.extend(tracks)
            logger.info("%s: collected %d tracks.", name, len(tracks))
        except Exception as exc:
            logger.warning("%s collector failed: %s", name, exc)

    logger.info("Total raw tracks collected: %d", len(raw_tracks))

    # ── 3. Normalize & deduplicate ────────────────────────────────────────
    from trendsync.processor.normalizer import Normalizer
    normalizer = Normalizer()
    merged = normalizer.merge(raw_tracks)
    logger.info("After normalization/deduplication: %d unique tracks.", len(merged))

    # ── 4. Rank ───────────────────────────────────────────────────────────
    from trendsync.processor.ranking_engine import RankingEngine
    engine = RankingEngine(
        weights={
            "tiktok_mentions": settings.weight_tiktok,
            "reels_usage": settings.weight_reels,
            "twitter_mentions": settings.weight_twitter,
            "spotify_streams": settings.weight_spotify,
            "youtube_views": settings.weight_youtube,
            "deezer_fans": settings.weight_deezer,
            "apple_music_plays": settings.weight_apple_music,
        }
    )
    ranked = engine.rank_tracks(merged)
    logger.info("Ranked %d tracks (after cross-validation filter).", len(ranked))

    if ranked:
        top5 = ranked[:5]
        logger.info(
            "Top 5: %s",
            [(t["title"], t["artist"], t["trend_score"]) for t in top5],
        )

    # ── 5. Update playlist ────────────────────────────────────────────────
    if dry_run:
        logger.info("DRY RUN — skipping Spotify playlist update.")
        return

    if not playlist_id:
        logger.warning(
            "TARGET_PLAYLIST_ID is not set — skipping playlist update. "
            "Set it in your .env or GitHub secrets."
        )
        return

    try:
        from trendsync.processor.playlist_manager import PlaylistManager
        manager = PlaylistManager(settings)
        manager.update_playlist(playlist_id, ranked)
        logger.info("Playlist %s updated successfully.", playlist_id)
    except Exception as exc:
        logger.error("Playlist update failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()

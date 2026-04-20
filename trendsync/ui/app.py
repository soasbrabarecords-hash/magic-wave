"""
TrendSync Curator — Streamlit Dashboard
========================================
Run with:
    streamlit run trendsync/ui/app.py

Sections:
1. ⚙️  API Configuration — enter / validate API keys (stored in session state only)
2. 📊 Trend Dashboard   — trigger data collection and view ranked tracks
3. 🎵 Playlist Manager  — update or inspect Spotify playlists
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure the project root is on sys.path when running via `streamlit run`
_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import streamlit as st

# ── Page config ──────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="TrendSync Curator",
    page_icon="🎵",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Session-state defaults ────────────────────────────────────────────────────

_API_FIELDS: dict[str, str] = {
    "SPOTIFY_CLIENT_ID": "Spotify Client ID",
    "SPOTIFY_CLIENT_SECRET": "Spotify Client Secret",
    "SPOTIFY_REFRESH_TOKEN": "Spotify Refresh Token",
    "YOUTUBE_API_KEY": "YouTube API Key",
    "TIKTOK_CLIENT_KEY": "TikTok Client Key",
    "TIKTOK_CLIENT_SECRET": "TikTok Client Secret",
    "TIKTOK_ACCESS_TOKEN": "TikTok Access Token",
    "INSTAGRAM_ACCESS_TOKEN": "Instagram Access Token",
    "TWITTER_BEARER_TOKEN": "Twitter Bearer Token",
    "DEEZER_APP_ID": "Deezer App ID",
    "DEEZER_ACCESS_TOKEN": "Deezer Access Token",
    "APPLE_MUSIC_KEY_ID": "Apple Music Key ID",
    "APPLE_MUSIC_TEAM_ID": "Apple Music Team ID",
    "APPLE_MUSIC_PRIVATE_KEY_PATH": "Apple Music Private Key Path",
}

if "api_keys" not in st.session_state:
    # Pre-fill from environment variables so existing .env is respected
    st.session_state["api_keys"] = {k: os.environ.get(k, "") for k in _API_FIELDS}

if "ranked_tracks" not in st.session_state:
    st.session_state["ranked_tracks"] = []

# ── Sidebar navigation ────────────────────────────────────────────────────────

st.sidebar.title("🎵 TrendSync Curator")
page = st.sidebar.radio(
    "Navigate",
    ["⚙️ API Configuration", "📊 Trend Dashboard", "🎵 Playlist Manager"],
)

# ── Helpers ───────────────────────────────────────────────────────────────────


def _inject_keys() -> None:
    """Copy session-state keys into environment variables for downstream use."""
    for key, value in st.session_state["api_keys"].items():
        if value:
            os.environ[key] = value


# ═════════════════════════════════════════════════════════════════════════════
# PAGE 1 — API Configuration
# ═════════════════════════════════════════════════════════════════════════════

if page == "⚙️ API Configuration":
    st.title("⚙️ API Configuration")
    st.markdown(
        "Enter your API keys below.  Values are stored **only in the current "
        "browser session** — they are never written to disk by this UI."
    )

    with st.form("api_config_form"):
        updated: dict[str, str] = {}
        for env_key, label in _API_FIELDS.items():
            is_secret = any(
                word in env_key
                for word in ("SECRET", "TOKEN", "KEY", "PASSWORD")
            ) and env_key not in ("SPOTIFY_CLIENT_ID", "DEEZER_APP_ID")
            value = st.text_input(
                label,
                value=st.session_state["api_keys"].get(env_key, ""),
                type="password" if is_secret else "default",
                key=f"input_{env_key}",
            )
            updated[env_key] = value

        submitted = st.form_submit_button("💾 Save Configuration")

    if submitted:
        st.session_state["api_keys"] = updated
        _inject_keys()
        st.success("Configuration saved to session state.")

    st.divider()
    st.subheader("Weight Overrides (optional)")
    st.markdown("Adjust how much each platform contributes to the trend score.")

    weight_cols = st.columns(4)
    weight_map = {
        "WEIGHT_TIKTOK": ("TikTok Mentions", 2.0),
        "WEIGHT_SPOTIFY": ("Spotify Streams", 1.5),
        "WEIGHT_YOUTUBE": ("YouTube Views", 1.5),
        "WEIGHT_REELS": ("Reels Usage", 1.0),
        "WEIGHT_TWITTER": ("Twitter Mentions", 1.0),
        "WEIGHT_DEEZER": ("Deezer Fans", 1.0),
        "WEIGHT_APPLE_MUSIC": ("Apple Music Plays", 1.0),
    }
    for i, (env_key, (label, default)) in enumerate(weight_map.items()):
        with weight_cols[i % 4]:
            val = st.number_input(
                label,
                min_value=0.0,
                max_value=10.0,
                value=float(os.environ.get(env_key, default)),
                step=0.1,
                key=f"weight_{env_key}",
            )
            os.environ[env_key] = str(val)

# ═════════════════════════════════════════════════════════════════════════════
# PAGE 2 — Trend Dashboard
# ═════════════════════════════════════════════════════════════════════════════

elif page == "📊 Trend Dashboard":
    st.title("📊 Trend Dashboard")

    col1, col2 = st.columns([3, 1])
    with col1:
        query = st.text_input("Search query", placeholder="e.g. summer hits 2025")
    with col2:
        limit = st.number_input("Max results per source", min_value=5, max_value=50, value=20)

    source_opts = ["Spotify", "YouTube", "TikTok", "Deezer"]
    sources = st.multiselect("Data sources", source_opts, default=source_opts)

    if st.button("🔍 Fetch & Rank Tracks"):
        _inject_keys()
        with st.spinner("Collecting data …"):
            raw_tracks: list[dict] = []

            if "Spotify" in sources:
                try:
                    from trendsync.collectors.spotify import SpotifyCollector
                    from trendsync.config.settings_manager import Settings
                    col = SpotifyCollector(Settings())
                    raw_tracks += (col.search(query, limit=limit) if query else col.fetch_trending(limit=limit))
                except Exception as exc:
                    st.warning(f"Spotify: {exc}")

            if "YouTube" in sources:
                try:
                    from trendsync.collectors.youtube import YouTubeCollector
                    from trendsync.config.settings_manager import Settings
                    col = YouTubeCollector(Settings())
                    raw_tracks += (col.search(query, limit=limit) if query else col.fetch_trending(limit=limit))
                except Exception as exc:
                    st.warning(f"YouTube: {exc}")

            if "TikTok" in sources:
                try:
                    from trendsync.collectors.tiktok import TikTokCollector
                    from trendsync.config.settings_manager import Settings
                    col = TikTokCollector(Settings())
                    raw_tracks += (col.search(query, limit=limit) if query else col.fetch_trending(limit=limit))
                except Exception as exc:
                    st.warning(f"TikTok: {exc}")

            if "Deezer" in sources:
                try:
                    from trendsync.collectors.deezer import DeezerCollector
                    from trendsync.config.settings_manager import Settings
                    col = DeezerCollector(Settings())
                    raw_tracks += (col.search(query, limit=limit) if query else col.fetch_trending(limit=limit))
                except Exception as exc:
                    st.warning(f"Deezer: {exc}")

        with st.spinner("Normalizing and ranking …"):
            try:
                from trendsync.processor.normalizer import Normalizer
                from trendsync.processor.ranking_engine import RankingEngine

                normalizer = Normalizer()
                engine = RankingEngine()

                merged = normalizer.merge(raw_tracks)
                ranked = engine.rank_tracks(merged)
                st.session_state["ranked_tracks"] = ranked
                st.success(f"Found {len(ranked)} ranked tracks (from {len(raw_tracks)} raw).")
            except Exception as exc:
                st.error(f"Processing error: {exc}")

    tracks = st.session_state.get("ranked_tracks", [])
    if tracks:
        import pandas as pd

        rows = []
        for t in tracks:
            m = t.get("metrics") or {}
            rows.append({
                "Title": t.get("title", ""),
                "Artist": t.get("artist", ""),
                "Score": round(t.get("trend_score", 0), 2),
                "TikTok": m.get("tiktok_mentions"),
                "Spotify": m.get("spotify_streams"),
                "YouTube": m.get("youtube_views"),
                "Deezer": m.get("deezer_fans"),
                "Twitter": m.get("twitter_mentions"),
            })

        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True, hide_index=True)

        st.bar_chart(df.set_index("Title")["Score"].head(20))

# ═════════════════════════════════════════════════════════════════════════════
# PAGE 3 — Playlist Manager
# ═════════════════════════════════════════════════════════════════════════════

elif page == "🎵 Playlist Manager":
    st.title("🎵 Playlist Manager")

    playlist_id = st.text_input("Spotify Playlist ID", placeholder="37i9dQZF1DXcBWIGoYBM5M")
    threshold = st.slider("Remove tracks with score below", 0.0, 200.0, 50.0, 5.0)

    col1, col2 = st.columns(2)

    with col1:
        if st.button("🔄 Update Playlist with Ranked Tracks"):
            ranked = st.session_state.get("ranked_tracks", [])
            if not ranked:
                st.warning("No ranked tracks yet — go to 📊 Trend Dashboard first.")
            elif not playlist_id:
                st.warning("Enter a Spotify Playlist ID.")
            else:
                _inject_keys()
                try:
                    from trendsync.processor.playlist_manager import PlaylistManager
                    from trendsync.config.settings_manager import Settings
                    mgr = PlaylistManager(Settings())
                    mgr.update_playlist(playlist_id, ranked)
                    st.success("Playlist updated successfully!")
                except Exception as exc:
                    st.error(f"Failed: {exc}")

    with col2:
        if st.button("🗑️ Remove Declining Tracks"):
            if not playlist_id:
                st.warning("Enter a Spotify Playlist ID.")
            else:
                _inject_keys()
                try:
                    from trendsync.processor.playlist_manager import PlaylistManager
                    from trendsync.config.settings_manager import Settings
                    mgr = PlaylistManager(Settings())
                    count = mgr.remove_declining(playlist_id, threshold)
                    st.success(f"Removed {count} declining track(s).")
                except Exception as exc:
                    st.error(f"Failed: {exc}")

    st.divider()
    st.subheader("💡 Suggest Playlist Title")
    keywords_raw = st.text_input("Trending keywords (comma-separated)", placeholder="summer, viral, chill")
    if st.button("Generate Title"):
        try:
            from trendsync.processor.playlist_manager import PlaylistManager
            keywords = [k.strip() for k in keywords_raw.split(",") if k.strip()]
            title = PlaylistManager.suggest_title(keywords)
            st.info(f"Suggested title: **{title}**")
        except Exception as exc:
            st.error(f"Error: {exc}")

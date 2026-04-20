# TrendSync Curator — Developer Guide

## Overview

**TrendSync Curator** is a music-intelligence application that crosses trend signals
(TikTok, Instagram Reels, Twitter/X) with consumption data (Spotify, YouTube, Deezer,
Apple Music) to generate and maintain ultra-relevant playlists.

---

## 1. Prerequisites

| Tool | Minimum Version |
|------|----------------|
| Python | 3.11 |
| pip | 23+ |

---

## 2. Environment Setup

### 2.1 Clone & enter the repo

```bash
git clone <repo-url>
cd magic-wave   # or your local clone directory
```

### 2.2 Create a virtual environment

```bash
python -m venv .venv
```

Activate it:

```bash
# macOS / Linux
source .venv/bin/activate

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
```

### 2.3 Install dependencies

```bash
pip install -r requirements.txt
```

### 2.4 Configure environment variables

```bash
cp .env.example .env
```

Open `.env` and fill in **all** the API keys and tokens.  
See the comments in `.env.example` for guidance on where to obtain each credential.

> **Security:** Never commit your real `.env` file.  
> It is listed in `.gitignore` by default.

---

## 3. Dependencies

| Package | Purpose |
|---------|---------|
| `pandas` | Data manipulation and analysis |
| `spotipy` | Spotify Web API wrapper |
| `google-api-python-client` | YouTube Data API v3 |
| `streamlit` | Interactive web dashboard |
| `tweepy` | Twitter/X API v2 client |
| `python-dotenv` | Load `.env` variables into `os.environ` |
| `requests` | HTTP client for Deezer, TikTok, Meta APIs |
| `PyJWT` | Sign Apple Music developer tokens (ES256) |
| `jsonschema` | Validate Track objects against the JSON Schema |

---

## 4. Running the Streamlit Dashboard

```bash
streamlit run trendsync/ui/app.py
```

The app opens at `http://localhost:8501`.  
Navigate to **⚙️ API Configuration** first to enter your credentials.

---

## 5. Running the Update Script

```bash
python main.py
```

This will:
1. Load credentials from `.env`
2. Collect trending tracks from all configured platforms
3. Normalise and deduplicate tracks
4. Rank them using the configured weights
5. Update the Spotify playlist specified by `TARGET_PLAYLIST_ID` in your `.env`

### Dry run (no Spotify writes)

```bash
DRY_RUN=true python main.py
```

---

## 6. Running Tests

```bash
pytest tests/ -v
```

---

## 7. Project Structure

```
trendsync/
├── collectors/          # API connectors (one file per platform)
├── processor/           # Ranking engine, normalizer, playlist manager
├── ui/                  # Streamlit dashboard
└── config/              # Settings / secrets management

schemas/
└── track_schema.json    # Unified Track JSON Schema

tests/
├── test_normalizer.py
└── test_ranking_engine.py

main.py                  # CLI entry point
.env.example             # Environment variable template
requirements.txt         # Python dependencies
.github/workflows/
└── update_playlists.yml # Scheduled GitHub Action (every 6 hours)
```

---

## 8. GitHub Actions — Automated Updates

The workflow at `.github/workflows/update_playlists.yml` runs every 6 hours.

Add all keys from `.env.example` as **GitHub Repository Secrets**
(`Settings → Secrets and variables → Actions → New repository secret`).

You can also trigger it manually via the **Actions** tab → "Update TrendSync Playlists" → "Run workflow".

---

## 9. Adding a New Collector

1. Create `trendsync/collectors/<platform>.py`.
2. Implement a class with `fetch_trending(limit) -> list[dict]` and `search(query, limit) -> list[dict]`.
3. Each returned dict should be a partial Track shape (see `schemas/track_schema.json`).
4. Register the collector in `main.py` by adding an entry to the `collectors` list.

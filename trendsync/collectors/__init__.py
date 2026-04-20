"""trendsync.collectors package.

Each sub-module exposes a collector class with at least:
- ``fetch_trending() -> list[dict]``: returns up to *n* trending tracks.
- ``search(query: str) -> list[dict]``: keyword search.

All returned dicts follow a partial Track shape (see schemas/track_schema.json)
and are intended to be passed through ``trendsync.processor.normalizer.Normalizer``
before being consumed by the ranking engine.
"""

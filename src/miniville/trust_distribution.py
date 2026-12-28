"""Bounded single-pass SQLite trust distribution histogram (v2.35)."""
from __future__ import annotations

import sqlite3
from typing import Any

_BUCKET_ORDER = ("hostile", "wary", "neutral", "trusted", "devoted")


def trust_histogram(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return 5-bucket histogram of living directed trust_scores edges."""
    rows = conn.execute(
        """SELECT
               CASE
                   WHEN t.trust < 25.0 THEN 'hostile'
                   WHEN t.trust < 45.0 THEN 'wary'
                   WHEN t.trust < 60.0 THEN 'neutral'
                   WHEN t.trust < 80.0 THEN 'trusted'
                   ELSE 'devoted'
               END AS bucket,
               COUNT(*) AS cnt,
               SUM(CASE WHEN t.grudge >= 10.0 THEN 1 ELSE 0 END) AS grudge_cnt
           FROM trust_scores t
           JOIN agents a1 ON a1.id = t.a_id
           JOIN agents a2 ON a2.id = t.b_id
           WHERE a1.alive = 1 AND a2.alive = 1
           GROUP BY bucket"""
    ).fetchall()
    counts = {b: 0 for b in _BUCKET_ORDER}
    grudge_pairs = 0
    for r in rows:
        counts[str(r["bucket"])] = int(r["cnt"])
        grudge_pairs += int(r["grudge_cnt"] or 0)
    total = sum(counts.values())
    return {
        "total_pairs": total,
        "grudge_pairs": grudge_pairs,
        "buckets": [
            {
                "bucket": b,
                "count": counts[b],
                "share": round(counts[b] / total, 4) if total else 0.0,
            }
            for b in _BUCKET_ORDER
        ],
    }

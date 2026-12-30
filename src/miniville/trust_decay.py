"""Gradual Trust Normalization & Stale Grudge Cooling (v1.53, v4.61).

Bounded daily SQLite step (<= 20 rows/day, zero in-memory graph):
`trust_scores` edges untouched for >= 45 days gently drift by 0.5 back toward
baseline 50.0, and stale grudges (> 0.5) cool by 0.5 toward 0.0 so dormant
relationships slowly mellow without being wiped out.
"""
from __future__ import annotations

import sqlite3
from typing import Any

INACTIVE_DAYS = 45
DRIFT_STEP = 0.5
GRUDGE_COOL_STEP = 0.5
MAX_ROWS_PER_DAY = 20


def daily_trust_drift(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Gently drift up to `MAX_ROWS_PER_DAY` dormant trust edges toward 50.0 and cool stale grudges."""
    cutoff = day - INACTIVE_DAYS
    try:
        rows = conn.execute(
            """
            SELECT a_id, b_id, trust, grudge
            FROM trust_scores
            WHERE last_updated_day <= ?
              AND (trust > 50.5 OR trust < 49.5 OR grudge > 0.5)
            ORDER BY last_updated_day ASC
            LIMIT ?
            """,
            (cutoff, MAX_ROWS_PER_DAY),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"adjusted": 0, "grudges_cooled": 0, "reason": "missing_table"}

    if not rows:
        return {"adjusted": 0, "grudges_cooled": 0}

    adjusted = 0
    grudges_cooled = 0
    for row in rows:
        t = float(row["trust"])
        g = float(row["grudge"])
        if t > 50.5:
            new_t = max(50.0, t - DRIFT_STEP)
        elif t < 49.5:
            new_t = min(50.0, t + DRIFT_STEP)
        else:
            new_t = t
        if g > 0.5:
            new_g = max(0.0, g - GRUDGE_COOL_STEP)
            grudges_cooled += 1
        else:
            new_g = g
        conn.execute(
            "UPDATE trust_scores SET trust = ?, grudge = ?, last_updated_day = ? WHERE a_id = ? AND b_id = ?",
            (round(new_t, 2), round(new_g, 2), day, int(row["a_id"]), int(row["b_id"])),
        )
        adjusted += 1

    return {"adjusted": adjusted, "grudges_cooled": grudges_cooled}

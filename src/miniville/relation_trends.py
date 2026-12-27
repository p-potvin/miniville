"""Cohesion & Trust Trend Calculator (v1.67).

Zero new tables, strictly bounded SQLite read-only query over the latest
`window_days` snapshots in `social_health_log` returning direction deltas
and a concise status label (`warming`, `stable`, or `cooling`).
"""
from __future__ import annotations

import sqlite3
from typing import Any


def compute_relation_trend(conn: sqlite3.Connection, window_days: int = 14) -> dict[str, Any]:
    """Compare oldest and newest snapshots within the recent `window_days` window."""
    cap = max(2, min(window_days, 90))
    try:
        rows = conn.execute(
            """
            SELECT day, cohesion_score, avg_trust, grudge_ratio
            FROM social_health_log
            ORDER BY day DESC
            LIMIT ?
            """,
            (cap,),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"samples": 0, "trend": "insufficient_data"}

    if len(rows) < 2:
        return {"samples": len(rows), "trend": "insufficient_data"}

    newest = rows[0]
    oldest = rows[-1]
    d_cohesion = round(float(newest["cohesion_score"]) - float(oldest["cohesion_score"]), 2)
    d_trust = round(float(newest["avg_trust"]) - float(oldest["avg_trust"]), 2)
    d_grudge = round(float(newest["grudge_ratio"]) - float(oldest["grudge_ratio"]), 4)

    if d_cohesion >= 2.0:
        label = "warming"
    elif d_cohesion <= -2.0:
        label = "cooling"
    else:
        label = "stable"

    return {
        "samples": len(rows),
        "from_day": int(oldest["day"]),
        "to_day": int(newest["day"]),
        "cohesion_delta": d_cohesion,
        "avg_trust_delta": d_trust,
        "grudge_ratio_delta": d_grudge,
        "trend": label,
    }

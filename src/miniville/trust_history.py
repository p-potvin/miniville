"""Daily Social Health Snapshots (v1.24).

Stores one compact row per day in `social_health_log` (~365 rows/year) so
the UI, TV director, and CLI can chart multi-year village trust, grudge,
polarization, and clique cohesion trends with minimal disk and RAM usage.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from . import relation_health


def ensure_trust_history_schema(conn: sqlite3.Connection) -> None:
    """Create the `social_health_log` table if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS social_health_log (
            day                INTEGER PRIMARY KEY,
            avg_trust          REAL NOT NULL,
            avg_reliability    REAL NOT NULL,
            grudge_ratio       REAL NOT NULL,
            polarization_index REAL NOT NULL,
            clique_count       INTEGER NOT NULL,
            clique_coverage    REAL NOT NULL,
            cohesion_score     REAL NOT NULL
        )
        """
    )


def record_daily_snapshot(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Record or update the single compact health row for `day`."""
    ensure_trust_history_schema(conn)
    m = relation_health.social_health_metrics(conn)
    conn.execute(
        """
        INSERT INTO social_health_log
            (day, avg_trust, avg_reliability, grudge_ratio, polarization_index,
             clique_count, clique_coverage, cohesion_score)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(day) DO UPDATE SET
            avg_trust = excluded.avg_trust,
            avg_reliability = excluded.avg_reliability,
            grudge_ratio = excluded.grudge_ratio,
            polarization_index = excluded.polarization_index,
            clique_count = excluded.clique_count,
            clique_coverage = excluded.clique_coverage,
            cohesion_score = excluded.cohesion_score
        """,
        (
            day,
            m["avg_trust"],
            m["avg_reliability"],
            m["grudge_ratio"],
            m["polarization_index"],
            m["clique_count"],
            m["clique_coverage"],
            m["cohesion_score"],
        ),
    )
    return {"recorded": True, "day": day, "cohesion_score": m["cohesion_score"]}


def list_history(conn: sqlite3.Connection, limit: int = 30) -> list[dict[str, Any]]:
    """Return the most recent `limit` daily snapshots in chronological order."""
    ensure_trust_history_schema(conn)
    rows = conn.execute(
        """
        SELECT * FROM social_health_log
        ORDER BY day DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in reversed(rows)]


def history_summary(conn: sqlite3.Connection, limit: int = 30) -> dict[str, Any]:
    series = list_history(conn, limit=limit)
    delta_cohesion = 0.0
    if len(series) >= 2:
        delta_cohesion = round(series[-1]["cohesion_score"] - series[0]["cohesion_score"], 1)
    return {
        "days_recorded": len(series),
        "delta_cohesion": delta_cohesion,
        "series": series,
    }

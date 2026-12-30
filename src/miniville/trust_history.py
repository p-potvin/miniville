"""Daily Social Health Snapshots (v1.24, v4.60, v5.28).

Stores one compact row per day in `social_health_log` (~365 rows/year) so
the UI, TV director, and CLI can chart multi-year village trust, grudge,
polarization, clique cohesion, active boycotts, and 7-day gossip volume
trends with minimal disk and RAM usage.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from . import relation_health


def ensure_trust_history_schema(conn: sqlite3.Connection) -> None:
    """Create or migrate the `social_health_log` table if absent/outdated."""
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
            cohesion_score     REAL NOT NULL,
            active_boycotts    INTEGER NOT NULL DEFAULT 0,
            gossip_items_7d    INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    cols = {
        row["name"]
        for row in conn.execute("PRAGMA table_info(social_health_log)").fetchall()
    }
    if "active_boycotts" not in cols:
        conn.execute(
            "ALTER TABLE social_health_log ADD COLUMN active_boycotts INTEGER NOT NULL DEFAULT 0"
        )
    if "gossip_items_7d" not in cols:
        conn.execute(
            "ALTER TABLE social_health_log ADD COLUMN gossip_items_7d INTEGER NOT NULL DEFAULT 0"
        )


def _count_active_boycotts(conn: sqlite3.Connection) -> int:
    try:
        row = conn.execute("SELECT COUNT(*) AS n FROM boycotts").fetchone()
        return int(row["n"] or 0) if row else 0
    except sqlite3.OperationalError:
        return 0


def _count_gossip_7d(conn: sqlite3.Connection, day: int) -> int:
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM gossip_items WHERE day >= ? AND day <= ?",
            (day - 6, day),
        ).fetchone()
        return int(row["n"] or 0) if row else 0
    except sqlite3.OperationalError:
        return 0


def record_daily_snapshot(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Record or update the single compact health row for `day`."""
    ensure_trust_history_schema(conn)
    m = relation_health.social_health_metrics(conn)
    active_boycotts = _count_active_boycotts(conn)
    gossip_items_7d = _count_gossip_7d(conn, day)
    conn.execute(
        """
        INSERT INTO social_health_log
            (day, avg_trust, avg_reliability, grudge_ratio, polarization_index,
             clique_count, clique_coverage, cohesion_score, active_boycotts, gossip_items_7d)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(day) DO UPDATE SET
            avg_trust = excluded.avg_trust,
            avg_reliability = excluded.avg_reliability,
            grudge_ratio = excluded.grudge_ratio,
            polarization_index = excluded.polarization_index,
            clique_count = excluded.clique_count,
            clique_coverage = excluded.clique_coverage,
            cohesion_score = excluded.cohesion_score,
            active_boycotts = excluded.active_boycotts,
            gossip_items_7d = excluded.gossip_items_7d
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
            active_boycotts,
            gossip_items_7d,
        ),
    )
    return {
        "recorded": True,
        "day": day,
        "cohesion_score": m["cohesion_score"],
        "active_boycotts": active_boycotts,
        "gossip_items_7d": gossip_items_7d,
    }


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


def history_headline(conn: sqlite3.Connection, limit: int = 30) -> str | None:
    """Return a concise observer headline summarizing multi-day social health trend."""
    hist = history_summary(conn, limit=limit)
    if hist["days_recorded"] < 2:
        return None
    latest = hist["series"][-1]
    sign = "+" if hist["delta_cohesion"] >= 0 else ""
    return (
        f"Trust trend: {sign}{hist['delta_cohesion']:.1f} cohesion over {hist['days_recorded']}d "
        f"({int(latest.get('gossip_items_7d') or 0)} gossip 7d, "
        f"{int(latest.get('active_boycotts') or 0)} boycott(s))."
    )

"""Bounded SQLite query for most recently updated trust_scores edges (v2.19, v5.20)."""
from __future__ import annotations

import sqlite3
from typing import Any


def recent_trust_changes(
    conn: sqlite3.Connection,
    *,
    limit: int = 20,
    min_day: int = 0,
) -> list[dict[str, Any]]:
    """Return bounded list of recently updated directed trust edges for living residents."""
    lim = max(1, min(int(limit), 100))
    day_floor = max(0, int(min_day))
    rows = conn.execute(
        """SELECT
               t.a_id,
               a1.name AS a_name,
               t.b_id,
               a2.name AS b_name,
               ROUND(t.trust, 2) AS trust,
               ROUND(t.reliability, 2) AS reliability,
               ROUND(t.grudge, 2) AS grudge,
               t.last_updated_day AS day,
               COALESCE(NULLIF(t.reason, ''), 'unspecified') AS reason
           FROM trust_scores t
           JOIN agents a1 ON a1.id = t.a_id
           JOIN agents a2 ON a2.id = t.b_id
           WHERE a1.alive = 1 AND a2.alive = 1 AND t.last_updated_day >= ?
           ORDER BY t.last_updated_day DESC, ABS(t.trust - 50.0) + t.grudge DESC, t.a_id ASC
           LIMIT ?""",
        (day_floor, lim),
    ).fetchall()
    return [
        {
            "a_id": int(r["a_id"]),
            "a_name": str(r["a_name"]),
            "b_id": int(r["b_id"]),
            "b_name": str(r["b_name"]),
            "trust": float(r["trust"]),
            "reliability": float(r["reliability"]),
            "grudge": float(r["grudge"]),
            "day": int(r["day"]),
            "reason": str(r["reason"]),
        }
        for r in rows
    ]


def recent_changes_summary(
    conn: sqlite3.Connection,
    *,
    limit: int = 20,
    min_day: int = 0,
) -> dict[str, Any]:
    """Summarize recently updated trust edges and count those with active grudges."""
    items = recent_trust_changes(conn, limit=limit, min_day=min_day)
    grudge_events = sum(1 for it in items if float(it.get("grudge") or 0.0) > 0.0)
    latest_day = max((int(it["day"]) for it in items), default=0)
    return {
        "total": len(items),
        "grudge_events": grudge_events,
        "latest_day": latest_day,
        "edges": items,
    }


def recent_changes_headline(
    conn: sqlite3.Connection,
    *,
    limit: int = 20,
    min_day: int = 0,
) -> str | None:
    """Return a concise observer headline summarizing recent trust churn."""
    summary = recent_changes_summary(conn, limit=limit, min_day=min_day)
    if summary["total"] == 0:
        return None
    return (
        f"Recent trust churn: {summary['total']} edge(s) updated through day "
        f"{summary['latest_day']} ({summary['grudge_events']} with active grudges)."
    )

"""Bounded SQLite ranking of most polarizing/controversial residents (v2.51)."""
from __future__ import annotations

import sqlite3
from typing import Any


def polarizing_residents(
    conn: sqlite3.Connection,
    *,
    limit: int = 10,
    min_raters: int = 2,
) -> list[dict[str, Any]]:
    """Rank living residents by incoming trust spread (MAX - MIN)."""
    lim = max(1, min(int(limit), 50))
    floor = max(2, int(min_raters))
    rows = conn.execute(
        """SELECT
               a.id AS agent_id,
               a.name AS name,
               COUNT(*) AS raters,
               ROUND(MIN(t.trust), 2) AS min_trust,
               ROUND(MAX(t.trust), 2) AS max_trust,
               ROUND(MAX(t.trust) - MIN(t.trust), 2) AS spread,
               ROUND(AVG(t.trust), 2) AS avg_trust
           FROM trust_scores t
           JOIN agents a ON a.id = t.b_id
           JOIN agents r ON r.id = t.a_id
           WHERE a.alive = 1 AND r.alive = 1
           GROUP BY a.id, a.name
           HAVING COUNT(*) >= ?
           ORDER BY spread DESC, raters DESC, a.id ASC
           LIMIT ?""",
        (floor, lim),
    ).fetchall()
    return [
        {
            "agent_id": int(r["agent_id"]),
            "name": str(r["name"]),
            "raters": int(r["raters"]),
            "min_trust": float(r["min_trust"]),
            "max_trust": float(r["max_trust"]),
            "spread": float(r["spread"]),
            "avg_trust": float(r["avg_trust"]),
        }
        for r in rows
    ]


def polarity_summary(
    conn: sqlite3.Connection,
    *,
    limit: int = 10,
    min_raters: int = 2,
) -> dict[str, Any]:
    """Summarize polarizing residents, counting high-spread cases (spread >= 30.0)."""
    items = polarizing_residents(conn, limit=limit, min_raters=min_raters)
    high_spread = sum(1 for it in items if float(it.get("spread") or 0.0) >= 30.0)
    return {
        "total": len(items),
        "high_spread_count": high_spread,
        "most_polarizing": items[0] if items else None,
        "residents": items,
    }

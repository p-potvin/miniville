"""Bounded SQLite detector for socially isolated living residents (v2.83, v5.13)."""
from __future__ import annotations

import sqlite3
from typing import Any


def isolated_residents(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_trust: float = 55.0,
) -> list[dict[str, Any]]:
    """Rank living residents with the fewest incoming trusted allies (including 0)."""
    lim = max(1, min(int(limit), 50))
    t_floor = float(min_trust)
    rows = conn.execute(
        """SELECT
               a.id AS agent_id,
               a.name AS name,
               SUM(CASE WHEN t.a_id IS NOT NULL AND t.trust >= ? THEN 1 ELSE 0 END) AS ally_count,
               SUM(CASE WHEN t.a_id IS NOT NULL AND t.grudge >= 10.0 THEN 1 ELSE 0 END) AS rival_count,
               COUNT(t.a_id) AS rater_count,
               ROUND(COALESCE(AVG(t.trust), 50.0), 2) AS avg_incoming_trust
           FROM agents a
           LEFT JOIN (
               SELECT ts.a_id, ts.b_id, ts.trust, ts.grudge
               FROM trust_scores ts
               JOIN agents r ON r.id = ts.a_id
               WHERE r.alive = 1
           ) t ON t.b_id = a.id
           WHERE a.alive = 1
           GROUP BY a.id, a.name
           ORDER BY ally_count ASC, avg_incoming_trust ASC, rival_count DESC, a.id ASC
           LIMIT ?""",
        (t_floor, lim),
    ).fetchall()
    return [
        {
            "agent_id": int(r["agent_id"]),
            "name": str(r["name"]),
            "ally_count": int(r["ally_count"] or 0),
            "rival_count": int(r["rival_count"] or 0),
            "rater_count": int(r["rater_count"] or 0),
            "avg_incoming_trust": float(r["avg_incoming_trust"]),
        }
        for r in rows
    ]


def isolation_summary(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_trust: float = 55.0,
) -> dict[str, Any]:
    """Summarize socially isolated residents, highlighting those with zero trusted allies."""
    items = isolated_residents(conn, limit=limit, min_trust=min_trust)
    zero_allies = sum(1 for it in items if int(it.get("ally_count") or 0) == 0)
    return {
        "total_checked": len(items),
        "zero_ally_count": zero_allies,
        "most_isolated": items[0] if items else None,
        "residents": items,
    }


def isolation_headline(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_trust: float = 55.0,
) -> str | None:
    """Return a concise observer headline when any resident has zero trusted allies."""
    summary = isolation_summary(conn, limit=limit, min_trust=min_trust)
    top = summary.get("most_isolated")
    if not top or int(summary.get("zero_ally_count") or 0) == 0:
        return None
    rival_note = f", {top['rival_count']} rival(s)" if int(top["rival_count"]) > 0 else ""
    return (
        f"Isolated: {top['name']} has 0 trusted allies "
        f"(avg trust {top['avg_incoming_trust']:.0f}{rival_note}); "
        f"{summary['zero_ally_count']} resident(s) total."
    )

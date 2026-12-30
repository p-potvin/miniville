"""Bounded SQLite social-reach & broker ranking helper (v2.43, v5.21)."""
from __future__ import annotations

import sqlite3
from typing import Any


def social_reach(
    conn: sqlite3.Connection,
    *,
    limit: int = 10,
    min_trust: float = 60.0,
) -> list[dict[str, Any]]:
    """Rank living residents by number of high-trust outgoing allies and rivals."""
    lim = max(1, min(int(limit), 50))
    trust_floor = float(min_trust)
    rows = conn.execute(
        """SELECT
               a.id AS agent_id,
               a.name AS name,
               SUM(CASE WHEN t.trust >= ? THEN 1 ELSE 0 END) AS ally_count,
               SUM(CASE WHEN t.grudge >= 10.0 THEN 1 ELSE 0 END) AS rival_count,
               ROUND(AVG(CASE WHEN t.trust >= ? THEN t.trust END), 2) AS avg_ally_trust,
               COUNT(*) AS total_edges
           FROM trust_scores t
           JOIN agents a ON a.id = t.a_id
           JOIN agents b ON b.id = t.b_id
           WHERE a.alive = 1 AND b.alive = 1
           GROUP BY a.id, a.name
           ORDER BY ally_count DESC, avg_ally_trust DESC, a.id ASC
           LIMIT ?""",
        (trust_floor, trust_floor, lim),
    ).fetchall()
    return [
        {
            "agent_id": int(r["agent_id"]),
            "name": str(r["name"]),
            "ally_count": int(r["ally_count"] or 0),
            "rival_count": int(r["rival_count"] or 0),
            "avg_ally_trust": float(r["avg_ally_trust"]) if r["avg_ally_trust"] is not None else 0.0,
            "total_edges": int(r["total_edges"] or 0),
        }
        for r in rows
    ]


def reach_summary(
    conn: sqlite3.Connection,
    *,
    limit: int = 10,
    min_trust: float = 60.0,
) -> dict[str, Any]:
    """Summarize outgoing social reach and highlight the top connector."""
    items = social_reach(conn, limit=limit, min_trust=min_trust)
    avg_allies = round(sum(int(it["ally_count"]) for it in items) / len(items), 2) if items else 0.0
    return {
        "total": len(items),
        "avg_allies": avg_allies,
        "top_connector": items[0] if items else None,
        "residents": items,
    }


def reach_headline(
    conn: sqlite3.Connection,
    *,
    limit: int = 10,
    min_trust: float = 60.0,
) -> str | None:
    """Return a concise observer headline spotlighting the top connector."""
    summary = reach_summary(conn, limit=limit, min_trust=min_trust)
    top = summary.get("top_connector")
    if not top or int(top.get("ally_count") or 0) == 0:
        return None
    rival_note = f", {top['rival_count']} rival(s)" if int(top["rival_count"]) > 0 else ""
    return (
        f"Top connector: {top['name']} with {top['ally_count']} trusted ally/allies"
        f"{rival_note} (avg trust {top['avg_ally_trust']:.0f})."
    )

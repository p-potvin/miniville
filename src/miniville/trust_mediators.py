"""Bounded SQLite mediator finder for bridging two residents (v2.55, v5.12)."""
from __future__ import annotations

import sqlite3
from typing import Any


def find_mediators(
    conn: sqlite3.Connection,
    a_id: int,
    b_id: int,
    *,
    limit: int = 5,
    min_trust: float = 60.0,
) -> list[dict[str, Any]]:
    """Find living residents trusted by both a_id and b_id (potential peacemakers)."""
    aid, bid = int(a_id), int(b_id)
    lim = max(1, min(int(limit), 25))
    floor = float(min_trust)
    rows = conn.execute(
        """SELECT
               m.id AS agent_id,
               m.name AS name,
               ROUND(ta.trust, 2) AS a_trust_m,
               ROUND(tb.trust, 2) AS b_trust_m,
               ROUND((ta.trust + tb.trust) / 2.0, 2) AS bridge_score
           FROM trust_scores ta
           JOIN trust_scores tb ON tb.b_id = ta.b_id AND tb.a_id = ?
           JOIN agents m ON m.id = ta.b_id
           WHERE ta.a_id = ?
             AND m.alive = 1
             AND m.id NOT IN (?, ?)
             AND ta.trust >= ?
             AND tb.trust >= ?
           ORDER BY bridge_score DESC, m.id ASC
           LIMIT ?""",
        (bid, aid, aid, bid, floor, floor, lim),
    ).fetchall()
    return [
        {
            "agent_id": int(r["agent_id"]),
            "name": str(r["name"]),
            "a_trust_m": float(r["a_trust_m"]),
            "b_trust_m": float(r["b_trust_m"]),
            "bridge_score": float(r["bridge_score"]),
        }
        for r in rows
    ]


def mediator_summary(
    conn: sqlite3.Connection,
    a_id: int,
    b_id: int,
    *,
    limit: int = 5,
    min_trust: float = 60.0,
) -> dict[str, Any]:
    """Wrap find_mediators with availability flag and top peacemaker."""
    items = find_mediators(conn, a_id, b_id, limit=limit, min_trust=min_trust)
    return {
        "has_mediator": bool(items),
        "count": len(items),
        "best_mediator": items[0] if items else None,
        "mediators": items,
    }

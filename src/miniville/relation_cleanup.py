"""Deceased-Resident Relational Cleanup (v1.55).

Bounded daily SQLite step (<= 25 removals/day, zero in-memory graph):
removes deceased agents (`agents.alive = 0`) from active `clique_members`
and keeps `social_cliques.size` accurate across multi-generation runs.
"""
from __future__ import annotations

import sqlite3
from typing import Any

MAX_REMOVALS_PER_DAY = 25


def daily_deceased_clique_cleanup(conn: sqlite3.Connection) -> dict[str, Any]:
    """Remove deceased residents from `clique_members` and adjust circle sizes."""
    try:
        stale = conn.execute(
            """
            SELECT cm.clique_id, cm.agent_id
            FROM clique_members cm
            JOIN agents a ON a.id = cm.agent_id
            WHERE a.alive = 0
            LIMIT ?
            """,
            (MAX_REMOVALS_PER_DAY,),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"removed": 0, "reason": "missing_tables"}

    if not stale:
        return {"removed": 0}

    affected_cliques: set[int] = set()
    for row in stale:
        cid, aid = int(row["clique_id"]), int(row["agent_id"])
        conn.execute("DELETE FROM clique_members WHERE clique_id = ? AND agent_id = ?", (cid, aid))
        affected_cliques.add(cid)

    for cid in affected_cliques:
        cnt = conn.execute("SELECT COUNT(*) AS n FROM clique_members WHERE clique_id = ?", (cid,)).fetchone()["n"]
        conn.execute("UPDATE social_cliques SET size = ? WHERE id = ?", (int(cnt), cid))

    return {"removed": len(stale), "cliques_updated": len(affected_cliques)}

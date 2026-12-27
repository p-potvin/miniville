"""Cross-Clique Bridge Broker Scorer (v1.59).

Zero new tables, strictly bounded SQLite read-only query (`LIMIT <= 10`)
identifying residents who connect multiple active `social_cliques` via
warm trust bonds (`trust >= 55.0`, `grudge = 0`)—natural mediators and
town connectors.
"""
from __future__ import annotations

import sqlite3
from typing import Any

MIN_BRIDGE_TRUST = 55.0


def top_social_brokers(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    """Return up to `limit` residents ranked by cross-clique bridge reach."""
    cap = max(1, min(limit, 25))
    try:
        cday_row = conn.execute("SELECT MAX(day) AS d FROM social_cliques").fetchone()
        if not cday_row or cday_row["d"] is None:
            return []
        cday = int(cday_row["d"])

        rows = conn.execute(
            """
            SELECT a.id AS agent_id,
                   a.name,
                   COUNT(DISTINCT sc.id) AS cliques_connected,
                   COUNT(DISTINCT t.b_id) AS warm_contacts,
                   ROUND(AVG(t.trust), 1) AS avg_bridge_trust
            FROM agents a
            JOIN trust_scores t ON t.a_id = a.id AND t.trust >= ? AND t.grudge = 0
            JOIN clique_members cm ON cm.agent_id = t.b_id
            JOIN social_cliques sc ON sc.id = cm.clique_id AND sc.day = ?
            WHERE a.alive = 1 AND a.is_child = 0
            GROUP BY a.id
            HAVING cliques_connected >= 2
            ORDER BY cliques_connected DESC, warm_contacts DESC, avg_bridge_trust DESC
            LIMIT ?
            """,
            (MIN_BRIDGE_TRUST, cday, cap),
        ).fetchall()
    except sqlite3.OperationalError:
        return []

    return [dict(row) for row in rows]

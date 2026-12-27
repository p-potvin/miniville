"""Bounded SQLite leaderboard of most-trusted & most-distrusted residents (v2.11)."""
from __future__ import annotations

import sqlite3
from typing import Any


def trust_leaderboard(conn: sqlite3.Connection, *, limit: int = 10) -> dict[str, list[dict[str, Any]]]:
    """Return bounded top/bottom living residents by incoming trust & grudge averages."""
    lim = max(1, min(int(limit), 50))
    trusted_rows = conn.execute(
        """SELECT
               a.id AS agent_id,
               a.name AS name,
               COUNT(*) AS raters,
               ROUND(AVG(t.trust), 2) AS avg_trust,
               ROUND(AVG(t.reliability), 2) AS avg_reliability,
               ROUND(AVG(t.grudge), 2) AS avg_grudge
           FROM trust_scores t
           JOIN agents a ON a.id = t.b_id
           WHERE a.alive = 1
           GROUP BY a.id, a.name
           ORDER BY avg_trust DESC, raters DESC, a.id ASC
           LIMIT ?""",
        (lim,),
    ).fetchall()
    distrusted_rows = conn.execute(
        """SELECT
               a.id AS agent_id,
               a.name AS name,
               COUNT(*) AS raters,
               ROUND(AVG(t.trust), 2) AS avg_trust,
               ROUND(AVG(t.reliability), 2) AS avg_reliability,
               ROUND(AVG(t.grudge), 2) AS avg_grudge
           FROM trust_scores t
           JOIN agents a ON a.id = t.b_id
           WHERE a.alive = 1
           GROUP BY a.id, a.name
           ORDER BY avg_grudge DESC, avg_trust ASC, a.id ASC
           LIMIT ?""",
        (lim,),
    ).fetchall()

    def _fmt(rows):
        return [
            {
                "agent_id": int(r["agent_id"]),
                "name": str(r["name"]),
                "raters": int(r["raters"]),
                "avg_trust": float(r["avg_trust"]),
                "avg_reliability": float(r["avg_reliability"]),
                "avg_grudge": float(r["avg_grudge"]),
            }
            for r in rows
        ]

    return {
        "most_trusted": _fmt(trusted_rows),
        "most_distrusted": _fmt(distrusted_rows),
    }

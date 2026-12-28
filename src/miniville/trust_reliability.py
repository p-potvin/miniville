"""Bounded SQLite ranking of living residents by incoming reliability (v2.31)."""
from __future__ import annotations

import sqlite3
from typing import Any


def reliability_rankings(conn: sqlite3.Connection, *, limit: int = 10) -> dict[str, list[dict[str, Any]]]:
    """Return bounded top/bottom living residents by incoming reliability score."""
    lim = max(1, min(int(limit), 50))
    base_sql = """
        SELECT
            a.id AS agent_id,
            a.name AS name,
            COUNT(*) AS raters,
            ROUND(AVG(t.reliability), 2) AS avg_reliability,
            ROUND(AVG(t.trust), 2) AS avg_trust,
            ROUND(AVG(t.grudge), 2) AS avg_grudge
        FROM trust_scores t
        JOIN agents a ON a.id = t.b_id
        WHERE a.alive = 1
        GROUP BY a.id, a.name
        ORDER BY {order_by}
        LIMIT ?
    """
    high_rows = conn.execute(
        base_sql.format(order_by="avg_reliability DESC, raters DESC, a.id ASC"),
        (lim,),
    ).fetchall()
    low_rows = conn.execute(
        base_sql.format(order_by="avg_reliability ASC, avg_grudge DESC, a.id ASC"),
        (lim,),
    ).fetchall()

    def _fmt(rows):
        return [
            {
                "agent_id": int(r["agent_id"]),
                "name": str(r["name"]),
                "raters": int(r["raters"]),
                "avg_reliability": float(r["avg_reliability"]),
                "avg_trust": float(r["avg_trust"]),
                "avg_grudge": float(r["avg_grudge"]),
            }
            for r in rows
        ]

    return {
        "most_reliable": _fmt(high_rows),
        "least_reliable": _fmt(low_rows),
    }

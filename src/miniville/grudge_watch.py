"""Bounded SQLite query for active grudge hotspots & truce candidates (v2.23)."""
from __future__ import annotations

import sqlite3
from typing import Any


def active_grudges(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_grudge: float = 10.0,
) -> list[dict[str, Any]]:
    """Return bounded list of active high-grudge directed edges between living residents."""
    lim = max(1, min(int(limit), 100))
    floor = max(0.0, float(min_grudge))
    rows = conn.execute(
        """SELECT
               t.a_id,
               a1.name AS a_name,
               t.b_id,
               a2.name AS b_name,
               ROUND(t.grudge, 2) AS grudge,
               ROUND(t.trust, 2) AS trust,
               ROUND(COALESCE(rev.grudge, 0.0), 2) AS reverse_grudge,
               t.last_updated_day AS day,
               COALESCE(NULLIF(t.reason, ''), 'unspecified') AS reason
           FROM trust_scores t
           JOIN agents a1 ON a1.id = t.a_id
           JOIN agents a2 ON a2.id = t.b_id
           LEFT JOIN trust_scores rev ON rev.a_id = t.b_id AND rev.b_id = t.a_id
           WHERE a1.alive = 1 AND a2.alive = 1 AND t.grudge >= ?
           ORDER BY t.grudge DESC, t.trust ASC, t.a_id ASC
           LIMIT ?""",
        (floor, lim),
    ).fetchall()
    return [
        {
            "a_id": int(r["a_id"]),
            "a_name": str(r["a_name"]),
            "b_id": int(r["b_id"]),
            "b_name": str(r["b_name"]),
            "grudge": float(r["grudge"]),
            "trust": float(r["trust"]),
            "reverse_grudge": float(r["reverse_grudge"]),
            "mutual_feud": float(r["reverse_grudge"]) >= floor,
            "day": int(r["day"]),
            "reason": str(r["reason"]),
        }
        for r in rows
    ]

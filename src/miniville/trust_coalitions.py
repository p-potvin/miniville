"""Bounded SQLite shared-rival coalition detector (v2.59)."""
from __future__ import annotations

import sqlite3
from typing import Any


def shared_rival_coalitions(
    conn: sqlite3.Connection,
    *,
    limit: int = 10,
    min_grudge: float = 10.0,
) -> list[dict[str, Any]]:
    """Find living resident pairs holding grudges against the same living target."""
    lim = max(1, min(int(limit), 50))
    floor = max(1.0, float(min_grudge))
    rows = conn.execute(
        """SELECT
               a.id AS a_id,
               a.name AS a_name,
               b.id AS b_id,
               b.name AS b_name,
               tgt.id AS target_id,
               tgt.name AS target_name,
               ROUND(t1.grudge, 2) AS a_grudge,
               ROUND(t2.grudge, 2) AS b_grudge,
               ROUND(t1.grudge + t2.grudge, 2) AS combined_grudge
           FROM trust_scores t1
           JOIN trust_scores t2 ON t2.b_id = t1.b_id AND t2.a_id > t1.a_id
           JOIN agents a ON a.id = t1.a_id
           JOIN agents b ON b.id = t2.a_id
           JOIN agents tgt ON tgt.id = t1.b_id
           WHERE a.alive = 1 AND b.alive = 1 AND tgt.alive = 1
             AND t1.grudge >= ? AND t2.grudge >= ?
           ORDER BY combined_grudge DESC, tgt.id ASC, a.id ASC
           LIMIT ?""",
        (floor, floor, lim),
    ).fetchall()
    return [
        {
            "a_id": int(r["a_id"]),
            "a_name": str(r["a_name"]),
            "b_id": int(r["b_id"]),
            "b_name": str(r["b_name"]),
            "target_id": int(r["target_id"]),
            "target_name": str(r["target_name"]),
            "a_grudge": float(r["a_grudge"]),
            "b_grudge": float(r["b_grudge"]),
            "combined_grudge": float(r["combined_grudge"]),
        }
        for r in rows
    ]

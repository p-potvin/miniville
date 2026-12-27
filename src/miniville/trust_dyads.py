"""Bounded SQLite self-join helper for strongest mutual bonds & rivalries (v2.15)."""
from __future__ import annotations

import sqlite3
from typing import Any


def top_mutual_dyads(conn: sqlite3.Connection, *, limit: int = 10) -> dict[str, list[dict[str, Any]]]:
    """Return bounded strongest mutual trust bonds and hottest mutual rivalries."""
    lim = max(1, min(int(limit), 50))
    base_sql = """
        SELECT
            a1.id AS a_id,
            a1.name AS a_name,
            a2.id AS b_id,
            a2.name AS b_name,
            ROUND((t1.trust + t2.trust) / 2.0, 2) AS mutual_trust,
            ROUND((t1.reliability + t2.reliability) / 2.0, 2) AS mutual_reliability,
            ROUND((t1.grudge + t2.grudge) / 2.0, 2) AS mutual_grudge
        FROM trust_scores t1
        JOIN trust_scores t2 ON t2.a_id = t1.b_id AND t2.b_id = t1.a_id
        JOIN agents a1 ON a1.id = t1.a_id
        JOIN agents a2 ON a2.id = t1.b_id
        WHERE t1.a_id < t1.b_id AND a1.alive = 1 AND a2.alive = 1
        ORDER BY {order_by}
        LIMIT ?
    """
    bond_rows = conn.execute(
        base_sql.format(order_by="mutual_trust DESC, mutual_reliability DESC, a1.id ASC"),
        (lim,),
    ).fetchall()
    rival_rows = conn.execute(
        base_sql.format(order_by="mutual_grudge DESC, mutual_trust ASC, a1.id ASC"),
        (lim,),
    ).fetchall()

    def _fmt(rows):
        return [
            {
                "a_id": int(r["a_id"]),
                "a_name": str(r["a_name"]),
                "b_id": int(r["b_id"]),
                "b_name": str(r["b_name"]),
                "mutual_trust": float(r["mutual_trust"]),
                "mutual_reliability": float(r["mutual_reliability"]),
                "mutual_grudge": float(r["mutual_grudge"]),
            }
            for r in rows
        ]

    return {
        "strongest_bonds": _fmt(bond_rows),
        "hottest_rivalries": _fmt(rival_rows),
    }

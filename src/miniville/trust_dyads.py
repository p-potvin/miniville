"""Bounded SQLite self-join helper for strongest mutual bonds & rivalries (v2.15, v5.26)."""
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


def dyads_summary(conn: sqlite3.Connection, *, limit: int = 10) -> dict[str, Any]:
    """Summarize strongest mutual bonds and active mutual rivalries."""
    dyads = top_mutual_dyads(conn, limit=limit)
    active_rivals = [r for r in dyads["hottest_rivalries"] if float(r.get("mutual_grudge") or 0.0) > 0.0]
    return {
        "top_bond": dyads["strongest_bonds"][0] if dyads["strongest_bonds"] else None,
        "hottest_rivalry": active_rivals[0] if active_rivals else None,
        "bond_count": len(dyads["strongest_bonds"]),
        "rivalry_count": len(active_rivals),
        "strongest_bonds": dyads["strongest_bonds"],
        "hottest_rivalries": active_rivals,
    }


def dyads_headline(conn: sqlite3.Connection, *, limit: int = 10) -> str | None:
    """Return a concise observer headline for the hottest rivalry or top bond."""
    s = dyads_summary(conn, limit=limit)
    if s["hottest_rivalry"]:
        r = s["hottest_rivalry"]
        return (
            f"Hottest mutual rivalry: {r['a_name']} vs {r['b_name']} "
            f"(avg grudge {r['mutual_grudge']:.1f}, avg trust {r['mutual_trust']:.0f})."
        )
    if s["top_bond"]:
        b = s["top_bond"]
        return (
            f"Top mutual bond: {b['a_name']} & {b['b_name']} "
            f"(avg trust {b['mutual_trust']:.0f}, avg reliability {b['mutual_reliability']:.0f})."
        )
    return None

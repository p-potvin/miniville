"""Bounded SQLite mutual-bond finder for strongest reciprocal allies (v2.75, v5.17)."""
from __future__ import annotations

import sqlite3
from typing import Any


def mutual_bonds(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_trust: float = 65.0,
    max_grudge: float = 5.0,
) -> list[dict[str, Any]]:
    """Return unordered living pairs with strong mutual trust and low grudge."""
    lim = max(1, min(int(limit), 50))
    t_floor = float(min_trust)
    g_cap = max(0.0, float(max_grudge))
    rows = conn.execute(
        """SELECT
               a.id AS a_id,
               a.name AS a_name,
               b.id AS b_id,
               b.name AS b_name,
               ROUND(t1.trust, 2) AS a_trust_b,
               ROUND(t2.trust, 2) AS b_trust_a,
               ROUND((t1.trust + t2.trust) / 2.0, 2) AS avg_trust,
               ROUND((t1.reliability + t2.reliability) / 2.0, 2) AS avg_reliability,
               ROUND((t1.trust + t2.trust) / 2.0 + (t1.reliability + t2.reliability) / 4.0, 2) AS bond_strength
           FROM trust_scores t1
           JOIN trust_scores t2 ON t2.a_id = t1.b_id AND t2.b_id = t1.a_id
           JOIN agents a ON a.id = t1.a_id
           JOIN agents b ON b.id = t1.b_id
           WHERE t1.a_id < t1.b_id
             AND a.alive = 1 AND b.alive = 1
             AND t1.trust >= ? AND t2.trust >= ?
             AND t1.grudge <= ? AND t2.grudge <= ?
           ORDER BY bond_strength DESC, avg_trust DESC, a.id ASC
           LIMIT ?""",
        (t_floor, t_floor, g_cap, g_cap, lim),
    ).fetchall()
    return [
        {
            "a_id": int(r["a_id"]),
            "a_name": str(r["a_name"]),
            "b_id": int(r["b_id"]),
            "b_name": str(r["b_name"]),
            "a_trust_b": float(r["a_trust_b"]),
            "b_trust_a": float(r["b_trust_a"]),
            "avg_trust": float(r["avg_trust"]),
            "avg_reliability": float(r["avg_reliability"]),
            "bond_strength": float(r["bond_strength"]),
        }
        for r in rows
    ]


def bonds_summary(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_trust: float = 65.0,
    max_grudge: float = 5.0,
) -> dict[str, Any]:
    """Summarize strongest reciprocal bonds and return average bond strength."""
    items = mutual_bonds(conn, limit=limit, min_trust=min_trust, max_grudge=max_grudge)
    avg_strength = round(sum(float(it["bond_strength"]) for it in items) / len(items), 2) if items else 0.0
    return {
        "total": len(items),
        "avg_bond_strength": avg_strength,
        "strongest_bond": items[0] if items else None,
        "bonds": items,
    }


def bonds_headline(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_trust: float = 65.0,
    max_grudge: float = 5.0,
) -> str | None:
    """Return a concise observer headline for the strongest mutual bond in town."""
    summary = bonds_summary(conn, limit=limit, min_trust=min_trust, max_grudge=max_grudge)
    top = summary.get("strongest_bond")
    if not top:
        return None
    return (
        f"Strongest bond: {top['a_name']} & {top['b_name']} "
        f"(avg trust {top['avg_trust']:.0f}, strength {top['bond_strength']:.1f})."
    )

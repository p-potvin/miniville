"""Bounded SQLite query for the most asymmetric/lopsided trust pairs (v2.39, v5.16)."""
from __future__ import annotations

import sqlite3
from typing import Any


def asymmetric_pairs(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_gap: float = 15.0,
) -> list[dict[str, Any]]:
    """Return bounded list of living pairs with the largest trust gap."""
    lim = max(1, min(int(limit), 100))
    gap_floor = max(0.0, float(min_gap))
    rows = conn.execute(
        """SELECT
               a1.id AS a_id,
               a1.name AS a_name,
               a2.id AS b_id,
               a2.name AS b_name,
               ROUND(t1.trust, 2) AS a_to_b_trust,
               ROUND(t2.trust, 2) AS b_to_a_trust,
               ROUND(ABS(t1.trust - t2.trust), 2) AS gap
           FROM trust_scores t1
           JOIN trust_scores t2 ON t2.a_id = t1.b_id AND t2.b_id = t1.a_id
           JOIN agents a1 ON a1.id = t1.a_id
           JOIN agents a2 ON a2.id = t1.b_id
           WHERE t1.a_id < t1.b_id
             AND a1.alive = 1 AND a2.alive = 1
             AND ABS(t1.trust - t2.trust) >= ?
           ORDER BY gap DESC, a1.id ASC
           LIMIT ?""",
        (gap_floor, lim),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        a2b = float(r["a_to_b_trust"])
        b2a = float(r["b_to_a_trust"])
        out.append(
            {
                "a_id": int(r["a_id"]),
                "a_name": str(r["a_name"]),
                "b_id": int(r["b_id"]),
                "b_name": str(r["b_name"]),
                "a_to_b_trust": a2b,
                "b_to_a_trust": b2a,
                "gap": float(r["gap"]),
                "more_trusting": str(r["a_name"]) if a2b >= b2a else str(r["b_name"]),
            }
        )
    return out


def asymmetry_summary(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_gap: float = 15.0,
) -> dict[str, Any]:
    """Summarize lopsided trust pairs and count severe gaps (gap >= 30.0)."""
    items = asymmetric_pairs(conn, limit=limit, min_gap=min_gap)
    severe = sum(1 for it in items if float(it.get("gap") or 0.0) >= 30.0)
    return {
        "total": len(items),
        "severe_count": severe,
        "widest_gap": items[0] if items else None,
        "pairs": items,
    }


def asymmetry_headline(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_gap: float = 15.0,
) -> str | None:
    """Return a concise observer headline when a severe trust gap (gap >= 30) exists."""
    summary = asymmetry_summary(conn, limit=limit, min_gap=min_gap)
    top = summary.get("widest_gap")
    if not top or float(top.get("gap") or 0.0) < 30.0:
        return None
    return (
        f"Lopsided bond: {top['a_name']} vs {top['b_name']} "
        f"(gap {top['gap']:.0f}; {top['more_trusting']} trusts more)."
    )

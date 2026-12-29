"""Bounded SQLite conflict hotspot & mutual-feud detector (v2.71)."""
from __future__ import annotations

import sqlite3
from typing import Any


def feud_hotspots(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_grudge: float = 10.0,
) -> list[dict[str, Any]]:
    """Rank living resident pairs by escalating grudge pressure and mutual rivalry."""
    lim = max(1, min(int(limit), 50))
    floor = max(1.0, float(min_grudge))
    has_hardship = bool(
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='hardship_events'"
        ).fetchone()
    )
    hs_expr = (
        "CASE WHEN EXISTS (SELECT 1 FROM hardship_events h "
        "WHERE h.kind = 'feud_flareup' AND ((h.a_id = t.a_id AND h.b_id = t.b_id) "
        "OR (h.a_id = t.b_id AND h.b_id = t.a_id))) THEN 1 ELSE 0 END"
        if has_hardship
        else "0"
    )
    rows = conn.execute(
        f"""SELECT
               a.id AS a_id,
               a.name AS a_name,
               b.id AS b_id,
               b.name AS b_name,
               ROUND(t.trust, 2) AS trust,
               ROUND(t.grudge, 2) AS grudge,
               ROUND(COALESCE(rev.grudge, 0.0), 2) AS reverse_grudge,
               CASE WHEN COALESCE(rev.grudge, 0.0) >= ? THEN 1 ELSE 0 END AS mutual_feud,
               {hs_expr} AS hardship_linked,
               ROUND(t.grudge + COALESCE(rev.grudge, 0.0) - 0.25 * MAX(0.0, t.trust - 50.0)
                     + 5.0 * ({hs_expr}), 2) AS heat_score,
               COALESCE(t.reason, 'unspecified') AS reason
           FROM trust_scores t
           JOIN agents a ON a.id = t.a_id
           JOIN agents b ON b.id = t.b_id
           LEFT JOIN trust_scores rev ON rev.a_id = t.b_id AND rev.b_id = t.a_id
           WHERE a.alive = 1 AND b.alive = 1 AND t.grudge >= ?
           ORDER BY heat_score DESC, mutual_feud DESC, a.id ASC
           LIMIT ?""",
        (floor, floor, lim),
    ).fetchall()
    return [
        {
            "a_id": int(r["a_id"]),
            "a_name": str(r["a_name"]),
            "b_id": int(r["b_id"]),
            "b_name": str(r["b_name"]),
            "trust": float(r["trust"]),
            "grudge": float(r["grudge"]),
            "reverse_grudge": float(r["reverse_grudge"]),
            "mutual_feud": bool(r["mutual_feud"]),
            "hardship_linked": bool(r["hardship_linked"]),
            "heat_score": float(r["heat_score"]),
            "reason": str(r["reason"]),
        }
        for r in rows
    ]

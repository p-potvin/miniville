"""Bounded SQLite shared-rival coalition detector (v2.59, v5.15)."""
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
    cday = None
    try:
        crow = conn.execute("SELECT MAX(day) AS d FROM social_cliques").fetchone()
        if crow and crow["d"] is not None:
            cday = int(crow["d"])
    except sqlite3.OperationalError:
        pass

    out: list[dict[str, Any]] = []
    for r in rows:
        aid, bid = int(r["a_id"]), int(r["b_id"])
        same_clique = False
        if cday is not None:
            try:
                hit = conn.execute(
                    """SELECT 1 FROM clique_members ma
                       JOIN clique_members mb ON mb.clique_id = ma.clique_id
                       JOIN social_cliques sc ON sc.id = ma.clique_id AND sc.day = ?
                       WHERE ma.agent_id = ? AND mb.agent_id = ? LIMIT 1""",
                    (cday, aid, bid),
                ).fetchone()
                same_clique = hit is not None
            except sqlite3.OperationalError:
                pass
        out.append({
            "a_id": aid,
            "a_name": str(r["a_name"]),
            "b_id": bid,
            "b_name": str(r["b_name"]),
            "target_id": int(r["target_id"]),
            "target_name": str(r["target_name"]),
            "a_grudge": float(r["a_grudge"]),
            "b_grudge": float(r["b_grudge"]),
            "combined_grudge": float(r["combined_grudge"]),
            "same_clique": same_clique,
        })
    return out


def coalitions_summary(
    conn: sqlite3.Connection,
    *,
    limit: int = 10,
    min_grudge: float = 10.0,
) -> dict[str, Any]:
    """Summarize shared-rival coalitions, distinguishing same-clique pile-ons."""
    items = shared_rival_coalitions(conn, limit=limit, min_grudge=min_grudge)
    pileons = [it for it in items if it.get("same_clique")]
    top = pileons[0] if pileons else (items[0] if items else None)
    return {
        "total": len(items),
        "clique_pileons": len(pileons),
        "shared_rivals": len(items) - len(pileons),
        "top_coalition": top,
        "items": items,
    }


def coalition_headline(
    conn: sqlite3.Connection,
    *,
    limit: int = 10,
    min_grudge: float = 10.0,
) -> str | None:
    """Return a concise observer headline for the top shared-rival coalition."""
    summary = coalitions_summary(conn, limit=limit, min_grudge=min_grudge)
    top = summary.get("top_coalition")
    if not top:
        return None
    kind = "clique pile-on" if top.get("same_clique") else "shared rival"
    return (
        f"Coalition ({kind}): {top['a_name']} and {top['b_name']} "
        f"target {top['target_name']} (combined grudge {top['combined_grudge']:.0f})."
    )

"""Bounded SQLite leaderboard of most-trusted & most-distrusted residents (v2.11, v5.27)."""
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


def leaderboard_summary(conn: sqlite3.Connection, *, limit: int = 10) -> dict[str, Any]:
    """Return top trusted and distrusted residents plus the avg_trust gap."""
    board = trust_leaderboard(conn, limit=limit)
    top_t = board["most_trusted"][0] if board["most_trusted"] else None
    top_d = board["most_distrusted"][0] if board["most_distrusted"] else None
    gap = round(float(top_t["avg_trust"]) - float(top_d["avg_trust"]), 2) if (top_t and top_d) else 0.0
    return {
        "top_trusted": top_t,
        "top_distrusted": top_d,
        "trust_gap": gap,
        "most_trusted": board["most_trusted"],
        "most_distrusted": board["most_distrusted"],
    }


def leaderboard_headline(conn: sqlite3.Connection, *, limit: int = 10) -> str | None:
    """Return a concise observer headline comparing top trusted and distrusted residents."""
    s = leaderboard_summary(conn, limit=limit)
    top_t = s["top_trusted"]
    top_d = s["top_distrusted"]
    if not top_t or not top_d:
        return None
    if top_t["agent_id"] == top_d["agent_id"]:
        return f"Trust leader: {top_t['name']} (avg trust {top_t['avg_trust']:.0f})."
    return (
        f"Trust leaderboard: {top_t['name']} leads ({top_t['avg_trust']:.0f}) vs "
        f"{top_d['name']} ({top_d['avg_trust']:.0f}, gap {s['trust_gap']:.0f})."
    )

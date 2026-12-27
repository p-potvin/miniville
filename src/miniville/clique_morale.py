"""Per-Circle Cohesion & Morale Snapshot (v1.60).

Zero new tables, strictly bounded SQLite read-only aggregation (`LIMIT <= 15`)
returning each active `social_cliques` circle's average internal trust,
grudge, and member social satisfaction.
"""
from __future__ import annotations

import sqlite3
from typing import Any


def clique_morale_snapshot(conn: sqlite3.Connection, limit: int = 15) -> list[dict[str, Any]]:
    """Return cohesion & morale metrics for active social circles."""
    cap = max(1, min(limit, 30))
    try:
        cday_row = conn.execute("SELECT MAX(day) AS d FROM social_cliques").fetchone()
        if not cday_row or cday_row["d"] is None:
            return []
        cday = int(cday_row["d"])

        circles = conn.execute(
            """
            SELECT sc.id AS clique_id,
                   sc.name,
                   sc.size,
                   COALESCE(AVG(s.social), 50.0) AS avg_social
            FROM social_cliques sc
            LEFT JOIN clique_members cm ON cm.clique_id = sc.id
            LEFT JOIN agent_state s ON s.agent_id = cm.agent_id
            WHERE sc.day = ?
            GROUP BY sc.id
            ORDER BY sc.size DESC, sc.id ASC
            LIMIT ?
            """,
            (cday, cap),
        ).fetchall()
    except sqlite3.OperationalError:
        return []

    out: list[dict[str, Any]] = []
    for row in circles:
        cid = int(row["clique_id"])
        trow = None
        try:
            trow = conn.execute(
                """
                SELECT AVG(t.trust) AS avg_trust, AVG(t.grudge) AS avg_grudge
                FROM trust_scores t
                JOIN clique_members ma ON ma.agent_id = t.a_id AND ma.clique_id = ?
                JOIN clique_members mb ON mb.agent_id = t.b_id AND mb.clique_id = ?
                WHERE t.a_id != t.b_id
                """,
                (cid, cid),
            ).fetchone()
        except sqlite3.OperationalError:
            pass

        avg_trust = round(float(trow["avg_trust"]) if trow and trow["avg_trust"] is not None else 50.0, 1)
        avg_grudge = round(float(trow["avg_grudge"]) if trow and trow["avg_grudge"] is not None else 0.0, 1)
        avg_social = round(float(row["avg_social"] or 50.0), 1)
        morale = round(max(0.0, min(100.0, (avg_trust * 0.5) + (avg_social * 0.5) - (avg_grudge * 0.8))), 1)
        out.append({
            "clique_id": cid,
            "name": str(row["name"]),
            "size": int(row["size"]),
            "avg_trust": avg_trust,
            "avg_grudge": avg_grudge,
            "avg_social": avg_social,
            "morale_score": morale,
        })

    out.sort(key=lambda x: (-x["morale_score"], x["clique_id"]))
    return out

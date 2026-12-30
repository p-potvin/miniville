"""Per-Circle Cohesion & Morale Snapshot (v1.60, v5.23).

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
                   COALESCE(AVG(s.social), 50.0) AS avg_social,
                   COALESCE(AVG(s.stress), 25.0) AS avg_stress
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

    crisis_drag = 0.0
    try:
        urow = conn.execute(
            "SELECT grid_status FROM utility_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if urow and urow["grid_status"] == "brownout":
            crisis_drag += 4.0
    except sqlite3.OperationalError:
        pass
    try:
        wrow = conn.execute(
            "SELECT severity FROM weather_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if wrow and wrow["severity"] is not None and int(wrow["severity"]) >= 2:
            crisis_drag += 4.0
    except sqlite3.OperationalError:
        pass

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

        gossip_net = 0
        try:
            grow = conn.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN sentiment = 'positive' THEN 1 ELSE 0 END), 0) AS pos,
                    COALESCE(SUM(CASE WHEN sentiment = 'negative' THEN 1 ELSE 0 END), 0) AS neg
                FROM gossip_items
                WHERE clique_id = ?
                """,
                (cid,),
            ).fetchone()
            if grow:
                gossip_net = int(grow["pos"]) - int(grow["neg"])
        except sqlite3.OperationalError:
            pass

        avg_trust = round(float(trow["avg_trust"]) if trow and trow["avg_trust"] is not None else 50.0, 1)
        avg_grudge = round(float(trow["avg_grudge"]) if trow and trow["avg_grudge"] is not None else 0.0, 1)
        avg_social = round(float(row["avg_social"] or 50.0), 1)
        avg_stress = round(float(row["avg_stress"] or 25.0), 1)
        stress_pen = max(0.0, avg_stress - 40.0) * 0.25
        gossip_adj = max(-10.0, min(6.0, gossip_net * (1.5 if gossip_net >= 0 else 2.5)))
        morale = round(
            max(0.0, min(100.0, (avg_trust * 0.5) + (avg_social * 0.5) - (avg_grudge * 0.8) - stress_pen + gossip_adj - crisis_drag)),
            1,
        )
        out.append({
            "clique_id": cid,
            "name": str(row["name"]),
            "size": int(row["size"]),
            "avg_trust": avg_trust,
            "avg_grudge": avg_grudge,
            "avg_social": avg_social,
            "avg_stress": avg_stress,
            "gossip_net": gossip_net,
            "crisis_drag": crisis_drag,
            "morale_score": morale,
        })

    out.sort(key=lambda x: (-x["morale_score"], x["clique_id"]))
    return out


def clique_morale_summary(conn: sqlite3.Connection, limit: int = 15) -> dict[str, Any]:
    """Return aggregate morale stats highlighting the warmest and most strained circles."""
    items = clique_morale_snapshot(conn, limit=limit)
    if not items:
        return {
            "count": 0,
            "avg_morale": 0.0,
            "top_circle": None,
            "lowest_circle": None,
            "items": [],
        }
    avg_morale = round(sum(float(it["morale_score"]) for it in items) / len(items), 1)
    return {
        "count": len(items),
        "avg_morale": avg_morale,
        "top_circle": items[0],
        "lowest_circle": items[-1],
        "items": items,
    }


def morale_headline(conn: sqlite3.Connection, limit: int = 15) -> str | None:
    """Return a concise observer headline spotlighting strained or leading circle morale."""
    summary = clique_morale_summary(conn, limit=limit)
    if summary["count"] == 0:
        return None
    low = summary["lowest_circle"]
    if low and float(low["morale_score"]) < 55.0:
        return (
            f"Circle morale strained: {low['name']} at {low['morale_score']}/100 "
            f"(avg grudge {low['avg_grudge']})."
        )
    top = summary["top_circle"]
    return (
        f"Circle morale steady: {top['name']} leads at {top['morale_score']}/100 "
        f"(avg {summary['avg_morale']}/100 across {summary['count']} circle(s))."
    )

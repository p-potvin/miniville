"""Grudge-Driven Clique Exit & Coalition Turnover (v1.37).

Bounded daily SQLite step (<= 3 exits/day, zero in-memory graph):
if a resident holds an active grudge (>= 15.0) against at least 2 fellow
members of their current `social_cliques` circle, they leave that circle
and `social_cliques.size` is decremented accordingly.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import NOTABLE, emit
from .timekeeper import TICKS_PER_DAY

MIN_GRUDGE_THRESHOLD = 15.0
MIN_GRUDGED_PEERS = 2
MAX_EXITS_PER_DAY = 3


def daily_clique_exits(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Process up to `MAX_EXITS_PER_DAY` grudge-driven departures from active circles."""
    try:
        latest_day_row = conn.execute("SELECT MAX(day) AS d FROM social_cliques").fetchone()
    except sqlite3.OperationalError:
        return {"exits": 0, "reason": "no_cliques_table"}
    if not latest_day_row or latest_day_row["d"] is None:
        return {"exits": 0, "reason": "no_cliques"}
    cday = int(latest_day_row["d"])

    try:
        candidates = conn.execute(
            """
            SELECT cm.clique_id, cm.agent_id, sc.name AS clique_name, COUNT(*) AS hostile_peers
            FROM clique_members cm
            JOIN social_cliques sc ON sc.id = cm.clique_id AND sc.day = ?
            JOIN clique_members peer ON peer.clique_id = cm.clique_id AND peer.agent_id != cm.agent_id
            JOIN trust_scores t ON t.a_id = cm.agent_id AND t.b_id = peer.agent_id AND t.grudge >= ?
            GROUP BY cm.clique_id, cm.agent_id
            HAVING hostile_peers >= ?
            ORDER BY hostile_peers DESC
            LIMIT ?
            """,
            (cday, MIN_GRUDGE_THRESHOLD, MIN_GRUDGED_PEERS, MAX_EXITS_PER_DAY),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"exits": 0, "reason": "missing_tables"}

    exits = 0
    for row in candidates:
        cid, aid = int(row["clique_id"]), int(row["agent_id"])
        cname = str(row["clique_name"])
        conn.execute("DELETE FROM clique_members WHERE clique_id = ? AND agent_id = ?", (cid, aid))
        conn.execute("UPDATE social_cliques SET size = MAX(0, size - 1) WHERE id = ?", (cid,))
        ag = conn.execute("SELECT name FROM agents WHERE id = ?", (aid,)).fetchone()
        name = str(ag["name"]) if ag else f"Resident {aid}"
        try:
            from . import trust_ledger
            peers = conn.execute(
                "SELECT agent_id FROM clique_members WHERE clique_id = ? AND agent_id != ? "
                "ORDER BY agent_id ASC LIMIT 3",
                (cid, aid),
            ).fetchall()
            for pr in peers:
                trust_ledger.adjust_trust(
                    conn,
                    int(pr["agent_id"]),
                    aid,
                    day=day,
                    trust_delta=-1.5,
                    reliability_delta=-1.0,
                    reason="clique_exit",
                )
        except Exception:
            pass
        summary = f"{name} left {cname} after clashing with {row['hostile_peers']} members."
        try:
            from . import gossip
            gossip.ensure_gossip_schema(conn)
            src_id = int(peers[0]["agent_id"]) if peers else aid
            conn.execute(
                """INSERT INTO gossip_items
                   (day, source_id, subject_id, clique_id, sentiment, reach_count, trust_delta, summary)
                   VALUES (?, ?, ?, ?, 'negative', 2, -1.5, ?)""",
                (day, src_id, aid, cid, summary),
            )
        except Exception:
            pass
        emit(
            conn, day * TICKS_PER_DAY, "clique_exit",
            a=aid, importance=NOTABLE, clique_id=cid,
            summary=summary,
        )
        exits += 1

    return {"exits": exits}

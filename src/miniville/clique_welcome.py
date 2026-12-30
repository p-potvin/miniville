"""Bridge-Sponsored Clique Induction (v1.52).

Bounded daily SQLite step (<= 2 inductions/day, zero in-memory graph):
if a living adult outside any active `social_cliques` circle strongly trusts
(`trust >= 65.0`) at least 2 current members of a circle (size < 10), they
are welcomed into that circle and `social_cliques.size` is incremented.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import NOTABLE, emit
from .timekeeper import TICKS_PER_DAY

MIN_TRUST_TO_JOIN = 65.0
MIN_SPONSORS = 2
MAX_CLIQUE_SIZE = 10
MAX_INDUCTIONS_PER_DAY = 2


def daily_clique_inductions(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Induct up to `MAX_INDUCTIONS_PER_DAY` trusted outsiders into active circles."""
    try:
        cday_row = conn.execute("SELECT MAX(day) AS d FROM social_cliques").fetchone()
    except sqlite3.OperationalError:
        return {"inducted": 0, "reason": "no_cliques_table"}
    if not cday_row or cday_row["d"] is None:
        return {"inducted": 0, "reason": "no_cliques"}
    cday = int(cday_row["d"])

    try:
        candidates = conn.execute(
            """
            SELECT a.id AS agent_id, a.name AS agent_name,
                   cm.clique_id, sc.name AS clique_name,
                   COUNT(DISTINCT cm.agent_id) AS sponsors
            FROM agents a
            JOIN trust_scores t ON t.a_id = a.id AND t.trust >= ? AND t.grudge = 0
            JOIN clique_members cm ON cm.agent_id = t.b_id
            JOIN social_cliques sc ON sc.id = cm.clique_id AND sc.day = ? AND sc.size < ?
            WHERE a.alive = 1 AND a.is_child = 0
              AND NOT EXISTS (
                  SELECT 1 FROM clique_members existing
                  JOIN social_cliques es ON es.id = existing.clique_id AND es.day = ?
                  WHERE existing.agent_id = a.id
              )
            GROUP BY a.id, cm.clique_id
            HAVING sponsors >= ?
            ORDER BY sponsors DESC, a.id ASC
            LIMIT ?
            """,
            (MIN_TRUST_TO_JOIN, cday, MAX_CLIQUE_SIZE, cday, MIN_SPONSORS, MAX_INDUCTIONS_PER_DAY),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"inducted": 0, "reason": "missing_tables"}

    inducted = 0
    seen_agents: set[int] = set()
    for row in candidates:
        aid = int(row["agent_id"])
        if aid in seen_agents:
            continue
        cid = int(row["clique_id"])
        conn.execute(
            "INSERT OR IGNORE INTO clique_members (clique_id, agent_id) VALUES (?, ?)",
            (cid, aid),
        )
        conn.execute("UPDATE social_cliques SET size = size + 1 WHERE id = ?", (cid,))
        try:
            from . import trust_ledger
            sponsor_rows = conn.execute(
                """SELECT cm.agent_id AS sponsor_id
                   FROM clique_members cm
                   JOIN trust_scores t ON t.a_id = ? AND t.b_id = cm.agent_id
                   WHERE cm.clique_id = ? AND cm.agent_id != ?
                     AND t.trust >= ? AND t.grudge = 0
                   ORDER BY t.trust DESC
                   LIMIT 2""",
                (aid, cid, aid, MIN_TRUST_TO_JOIN),
            ).fetchall()
            for sr in sponsor_rows:
                trust_ledger.adjust_trust(
                    conn, int(sr["sponsor_id"]), aid, day,
                    trust_delta=1.5, reliability_delta=1.0,
                    reason="clique_welcome",
                )
        except Exception:
            pass
        summary = f"{row['agent_name']} joined {row['clique_name']} ({row['sponsors']} sponsors)."
        try:
            from . import gossip
            gossip.ensure_gossip_schema(conn)
            conn.execute(
                """INSERT INTO gossip_items
                   (day, source_id, subject_id, clique_id, sentiment, reach_count, trust_delta, summary)
                   VALUES (?, ?, ?, ?, 'positive', ?, 1.0, ?)""",
                (int(day), aid, aid, cid, int(row["sponsors"]), summary),
            )
        except Exception:
            pass
        emit(
            conn, day * TICKS_PER_DAY, "clique_induction",
            a=aid, importance=NOTABLE, clique_id=cid,
            summary=summary,
        )
        seen_agents.add(aid)
        inducted += 1

    return {"inducted": inducted}

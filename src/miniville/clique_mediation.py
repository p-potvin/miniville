"""Broker-Led Inter-Clique Rivalry Cooling (v1.68).

Bounded daily SQLite step (<= 1 mediation/day, zero in-memory graph):
when a grudge edge (`grudge >= 5.0`) connects members of two distinct
`social_cliques` and a cross-clique `social_brokers` connector trusts both
circles, the broker steps in to cool that edge (-3.0 grudge, +2.0 trust).
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import NOTABLE, emit
from .timekeeper import TICKS_PER_DAY
from . import social_brokers, trust_ledger

MIN_GRUDGE = 5.0
GRUDGE_DROP = -3.0
TRUST_LIFT = 2.0


def daily_broker_mediation(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Cool at most one cross-clique grudge using a trusted social broker."""
    brokers = social_brokers.top_social_brokers(conn, limit=1)
    if not brokers:
        return {"mediated": False, "reason": "no_broker"}
    broker = brokers[0]

    try:
        cday_row = conn.execute("SELECT MAX(day) AS d FROM social_cliques").fetchone()
        if not cday_row or cday_row["d"] is None:
            return {"mediated": False, "reason": "no_cliques"}
        cday = int(cday_row["d"])

        edge = conn.execute(
            """
            SELECT t.a_id, t.b_id, ma.clique_id AS clique_a_id, a.name AS a_name, b.name AS b_name, t.grudge
            FROM trust_scores t
            JOIN clique_members ma ON ma.agent_id = t.a_id
            JOIN social_cliques sa ON sa.id = ma.clique_id AND sa.day = ?
            JOIN clique_members mb ON mb.agent_id = t.b_id
            JOIN social_cliques sb ON sb.id = mb.clique_id AND sb.day = ?
            JOIN agents a ON a.id = t.a_id AND a.alive = 1
            JOIN agents b ON b.id = t.b_id AND b.alive = 1
            WHERE ma.clique_id != mb.clique_id
              AND t.grudge >= ?
            ORDER BY t.grudge DESC
            LIMIT 1
            """,
            (cday, cday, MIN_GRUDGE),
        ).fetchone()
    except sqlite3.OperationalError:
        return {"mediated": False, "reason": "missing_tables"}

    if not edge:
        return {"mediated": False, "reason": "no_cross_clique_grudge"}

    a_id, b_id = int(edge["a_id"]), int(edge["b_id"])
    trust_ledger.adjust_trust(
        conn, a_id, b_id, day,
        trust_delta=TRUST_LIFT, grudge_delta=GRUDGE_DROP, reason="broker_mediation",
    )
    broker_id = int(broker["agent_id"])
    for party in (a_id, b_id):
        if party != broker_id:
            trust_ledger.adjust_trust(
                conn, party, broker_id, day,
                trust_delta=1.5, reliability_delta=1.0,
                reason="clique_broker_mediation",
            )
    summary = f"{broker['name']} cooled cross-clique tension between {edge['a_name']} and {edge['b_name']}."
    try:
        from . import gossip
        gossip.ensure_gossip_schema(conn)
        conn.execute(
            """INSERT INTO gossip_items
               (day, source_id, subject_id, clique_id, sentiment, reach_count, trust_delta, summary)
               VALUES (?, ?, ?, ?, 'positive', 2, 1.5, ?)""",
            (int(day), a_id, broker_id, int(edge["clique_a_id"]), summary),
        )
    except Exception:
        pass
    emit(
        conn, day * TICKS_PER_DAY, "broker_mediation",
        a=int(broker["agent_id"]), b=a_id, importance=NOTABLE, summary=summary,
    )
    return {"mediated": True, "broker_id": int(broker["agent_id"]), "summary": summary}

"""Gossip Retraction & Rumor Pushback (v1.48).

Bounded daily SQLite step (<= 2 pushbacks/day, zero in-memory graph):
when a recent negative `gossip_items` entry hits a resident who has a loyal
high-trust ally (`trust >= 70.0`), the ally vouches for them—softening the
source's distrust (+1.5 trust, -1.0 grudge) and logging a notable event.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import NOTABLE, emit
from .timekeeper import TICKS_PER_DAY
from . import trust_ledger

MIN_DEFENDER_TRUST = 70.0
MAX_PUSHBACKS_PER_DAY = 2


def daily_rumor_pushback(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Run up to `MAX_PUSHBACKS_PER_DAY` loyal-ally pushbacks against negative gossip."""
    try:
        items = conn.execute(
            """
            SELECT g.id, g.source_id, g.subject_id,
                   src.name AS source_name,
                   sub.name AS subject_name
            FROM gossip_items g
            JOIN agents src ON src.id = g.source_id AND src.alive = 1
            JOIN agents sub ON sub.id = g.subject_id AND sub.alive = 1
            WHERE g.sentiment = 'negative'
              AND g.day >= ?
            ORDER BY g.day DESC, g.id DESC
            LIMIT 6
            """,
            (max(0, day - 3),),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"pushbacks": 0, "reason": "missing_tables"}

    if not items:
        return {"pushbacks": 0}

    pushbacks = 0
    for row in items:
        if pushbacks >= MAX_PUSHBACKS_PER_DAY:
            break
        src_id, sub_id = int(row["source_id"]), int(row["subject_id"])
        defender = conn.execute(
            """
            SELECT t.a_id, a.name
            FROM trust_scores t
            JOIN agents a ON a.id = t.a_id AND a.alive = 1 AND a.is_child = 0
            WHERE t.b_id = ? AND t.a_id != ? AND t.a_id != ? AND t.trust >= ?
            ORDER BY t.trust DESC
            LIMIT 1
            """,
            (sub_id, src_id, sub_id, MIN_DEFENDER_TRUST),
        ).fetchone()
        if not defender:
            continue

        def_id = int(defender["a_id"])
        trust_ledger.adjust_trust(
            conn, src_id, sub_id, day,
            trust_delta=1.5, grudge_delta=-1.0, reason="rumor_pushback",
        )
        trust_ledger.adjust_trust(
            conn, sub_id, def_id, day,
            trust_delta=2.0, reliability_delta=1.5, reason="rumor_defender",
        )
        summary = f"{defender['name']} defended {row['subject_name']} against a rumor from {row['source_name']}."
        try:
            conn.execute(
                """INSERT INTO gossip_items
                   (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
                   VALUES (?, ?, ?, 'positive', 2, 1.5, ?)""",
                (day, sub_id, def_id, summary),
            )
        except Exception:
            pass
        emit(
            conn, day * TICKS_PER_DAY, "rumor_pushback",
            a=def_id, b=sub_id, importance=NOTABLE,
            summary=summary,
        )
        pushbacks += 1

    return {"pushbacks": pushbacks}

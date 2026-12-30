"""Warm Inter-Clique Cooperation (v1.49).

Bounded 7-day cadence SQLite step (zero in-memory graph):
when two distinct `social_cliques` share >= 2 warm cross-clique trust edges
(`trust >= 65.0`) and have zero active grudge edges (`grudge >= 5.0`), they
emit a `clique_friendship` event and warm those bridge ties slightly (+1.0).
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import NOTABLE, emit
from .timekeeper import TICKS_PER_DAY
from . import trust_ledger

MIN_WARM_TRUST = 65.0
MIN_WARM_EDGES = 2
WARMTH_BUMP = 1.0


def maybe_clique_cooperation(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Detect and reinforce at most one cooperative clique pair."""
    try:
        cday_row = conn.execute("SELECT MAX(day) AS d FROM social_cliques").fetchone()
    except sqlite3.OperationalError:
        return {"cooperated": False, "reason": "no_cliques_table"}
    if not cday_row or cday_row["d"] is None:
        return {"cooperated": False, "reason": "no_cliques"}
    cday = int(cday_row["d"])

    pair = conn.execute(
        """
        SELECT CASE WHEN ma.clique_id < mb.clique_id THEN ma.clique_id ELSE mb.clique_id END AS ca,
               CASE WHEN ma.clique_id < mb.clique_id THEN mb.clique_id ELSE ma.clique_id END AS cb,
               COUNT(*) AS warm_edges
        FROM trust_scores t
        JOIN clique_members ma ON ma.agent_id = t.a_id
        JOIN social_cliques sa ON sa.id = ma.clique_id AND sa.day = ?
        JOIN clique_members mb ON mb.agent_id = t.b_id
        JOIN social_cliques sb ON sb.id = mb.clique_id AND sb.day = ?
        WHERE ma.clique_id != mb.clique_id
          AND t.trust >= ?
          AND t.grudge = 0
        GROUP BY ca, cb
        HAVING warm_edges >= ?
        ORDER BY warm_edges DESC
        LIMIT 1
        """,
        (cday, cday, MIN_WARM_TRUST, MIN_WARM_EDGES),
    ).fetchone()
    if not pair:
        return {"cooperated": False, "reason": "no_warm_pair"}

    ca, cb = int(pair["ca"]), int(pair["cb"])
    bridges = conn.execute(
        """
        SELECT t.a_id, t.b_id
        FROM trust_scores t
        JOIN clique_members ma ON ma.agent_id = t.a_id AND ma.clique_id IN (?, ?)
        JOIN clique_members mb ON mb.agent_id = t.b_id AND mb.clique_id IN (?, ?)
        WHERE ma.clique_id != mb.clique_id AND t.trust >= ? AND t.grudge = 0
        LIMIT 4
        """,
        (ca, cb, ca, cb, MIN_WARM_TRUST),
    ).fetchall()
    for br in bridges:
        trust_ledger.adjust_trust(
            conn, int(br["a_id"]), int(br["b_id"]), day,
            trust_delta=WARMTH_BUMP, reason="clique_cooperation",
        )

    names = {
        int(r["id"]): str(r["name"])
        for r in conn.execute("SELECT id, name FROM social_cliques WHERE id IN (?, ?)", (ca, cb)).fetchall()
    }
    summary = f"{names.get(ca, f'Circle {ca}')} and {names.get(cb, f'Circle {cb}')} deepened friendly ties ({len(bridges)} bridge links)."
    if bridges:
        try:
            from . import gossip
            gossip.ensure_gossip_schema(conn)
            conn.execute(
                """INSERT INTO gossip_items
                   (day, source_id, subject_id, clique_id, sentiment, reach_count, trust_delta, summary)
                   VALUES (?, ?, ?, ?, 'positive', ?, 1.0, ?)""",
                (int(day), int(bridges[0]["a_id"]), int(bridges[0]["b_id"]), ca, len(bridges), summary),
            )
        except Exception:
            pass
    emit(conn, day * TICKS_PER_DAY, "clique_friendship", importance=NOTABLE, summary=summary)
    return {"cooperated": True, "clique_a": ca, "clique_b": cb, "bridges": len(bridges), "summary": summary}

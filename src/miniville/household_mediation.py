"""Intra-Household Peace Talks (v1.56).

Bounded daily SQLite step (<= 2 talks/day, zero money moved):
when two living adults inside the same household carry a grudge >= 8.0,
a calm family talk softens the grudge (-4.0) and lifts affinity (+3.0)
and trust (+2.0) to keep shared homes resilient.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import NOTABLE, emit
from .timekeeper import TICKS_PER_DAY
from . import trust_ledger

MIN_GRUDGE = 8.0
GRUDGE_RELIEF = -4.0
TRUST_LIFT = 2.0
AFFINITY_LIFT = 3.0
MAX_TALKS_PER_DAY = 2


def _crisis_too_tense(conn: sqlite3.Connection) -> bool:
    try:
        urow = conn.execute(
            "SELECT grid_status FROM utility_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if urow and urow["grid_status"] == "brownout":
            return True
    except sqlite3.OperationalError:
        pass
    try:
        wrow = conn.execute(
            "SELECT severity FROM weather_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if wrow and wrow["severity"] is not None and int(wrow["severity"]) >= 3:
            return True
    except sqlite3.OperationalError:
        pass
    return False


def daily_household_mediation(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Run up to `MAX_TALKS_PER_DAY` bilateral intra-household peace talks."""
    if _crisis_too_tense(conn):
        return {"talks": 0, "reason": "crisis_tension"}
    try:
        rows = conn.execute(
            """
            SELECT t.a_id, t.b_id, a.name AS a_name, b.name AS b_name,
                   h.name AS hh_name, t.grudge
            FROM trust_scores t
            JOIN agents a ON a.id = t.a_id AND a.alive = 1 AND a.is_child = 0
            JOIN agents b ON b.id = t.b_id AND b.alive = 1 AND b.is_child = 0
            JOIN households h ON h.id = a.household_id
            WHERE a.household_id = b.household_id
              AND a.household_id IS NOT NULL
              AND t.grudge >= ?
            ORDER BY t.grudge DESC
            LIMIT ?
            """,
            (MIN_GRUDGE, MAX_TALKS_PER_DAY),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"talks": 0, "reason": "missing_tables"}

    talks = 0
    for row in rows:
        a_id, b_id = int(row["a_id"]), int(row["b_id"])
        trust_ledger.adjust_trust(
            conn, a_id, b_id, day,
            trust_delta=TRUST_LIFT, grudge_delta=GRUDGE_RELIEF, reason="household_peace_talk",
        )
        trust_ledger.adjust_trust(
            conn, b_id, a_id, day,
            trust_delta=TRUST_LIFT * 0.5, grudge_delta=GRUDGE_RELIEF * 0.5,
            reason="household_peace_talk_reply",
        )
        lo, hi = (a_id, b_id) if a_id < b_id else (b_id, a_id)
        conn.execute(
            "UPDATE relationships SET affinity = MIN(100.0, affinity + ?) WHERE a_id = ? AND b_id = ?",
            (AFFINITY_LIFT, lo, hi),
        )
        summary = f"{row['a_name']} and {row['b_name']} talked things through at {row['hh_name']}."
        try:
            from . import gossip
            gossip.ensure_gossip_schema(conn)
            conn.execute(
                """INSERT INTO gossip_items
                   (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
                   VALUES (?, ?, ?, 'positive', 1, 1.5, ?)""",
                (day, a_id, b_id, summary),
            )
        except Exception:
            pass
        emit(
            conn, day * TICKS_PER_DAY, "household_peace_talk",
            a=a_id, b=b_id, importance=NOTABLE,
            summary=summary,
        )
        talks += 1

    return {"talks": talks}

"""Allied Household Neighbor Check-Ins (v1.45).

Bounded daily SQLite step (<= 3 check-ins/day, zero money moved):
when a resident in an allied household (`household_alliances`) has low social
satisfaction (`social < 45`), a neighbor from the partner household stops by
to check in—lifting `social` by +4 and gently warming mutual trust (+1.5).
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import MINOR, emit
from .timekeeper import TICKS_PER_DAY
from . import trust_ledger

LOW_SOCIAL_THRESHOLD = 45
MAX_CHECKINS_PER_DAY = 3
SOCIAL_BOOST = 4
TRUST_WARMTH = 1.5


def daily_neighbor_checkins(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Run up to `MAX_CHECKINS_PER_DAY` supportive neighbor check-ins across alliances."""
    try:
        alliances = conn.execute(
            """
            SELECT hh_a_id, hh_b_id
            FROM household_alliances
            WHERE day = (SELECT MAX(day) FROM household_alliances)
            ORDER BY bridge_links DESC, avg_affinity DESC
            LIMIT 6
            """
        ).fetchall()
    except sqlite3.OperationalError:
        return {"checkins": 0, "reason": "no_alliances_table"}

    if not alliances:
        return {"checkins": 0, "reason": "no_alliances"}

    checkins = 0
    for al in alliances:
        if checkins >= MAX_CHECKINS_PER_DAY:
            break
        hh_a, hh_b = int(al["hh_a_id"]), int(al["hh_b_id"])
        lonely = conn.execute(
            """
            SELECT a.id, a.name, a.household_id
            FROM agents a JOIN agent_state s ON s.agent_id = a.id
            WHERE a.alive = 1 AND a.is_child = 0
              AND a.household_id IN (?, ?)
              AND s.social < ?
            ORDER BY s.social ASC LIMIT 1
            """,
            (hh_a, hh_b, LOW_SOCIAL_THRESHOLD),
        ).fetchone()
        if not lonely:
            continue
        other_hh = hh_b if int(lonely["household_id"]) == hh_a else hh_a
        visitor = conn.execute(
            """
            SELECT a.id, a.name
            FROM agents a
            WHERE a.alive = 1 AND a.is_child = 0 AND a.household_id = ?
            ORDER BY COALESCE(a.standing, 0) DESC, a.id ASC LIMIT 1
            """,
            (other_hh,),
        ).fetchone()
        if not visitor:
            continue

        lid, vid = int(lonely["id"]), int(visitor["id"])
        conn.execute(
            "UPDATE agent_state SET social = MIN(100, social + ?) WHERE agent_id = ?",
            (SOCIAL_BOOST, lid),
        )
        trust_ledger.adjust_trust(conn, lid, vid, day, trust_delta=TRUST_WARMTH, reason="neighbor_checkin")
        trust_ledger.adjust_trust(conn, vid, lid, day, trust_delta=TRUST_WARMTH * 0.5, reason="neighbor_checkin")
        emit(
            conn, day * TICKS_PER_DAY, "neighbor_checkin",
            a=vid, b=lid, importance=MINOR,
            summary=f"{visitor['name']} stopped by to check in on {lonely['name']}.",
        )
        checkins += 1

    return {"checkins": checkins}

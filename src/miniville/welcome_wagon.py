"""Newcomer Welcoming & Early Social Integration (v1.39).

Bounded daily SQLite step (<= 2 welcomes/day, zero in-memory graph):
identifies isolated adult residents with zero rows in `trust_scores` and
pairs them with a well-trusted resident (`standing >= 0`) who welcomes them
to town—seeding a warm `relationships` edge and initial mutual trust so no
newcomer remains permanently disconnected.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import NOTABLE, emit
from .timekeeper import TICKS_PER_DAY
from . import trust_ledger

MAX_WELCOMES_PER_DAY = 2
WELCOME_TRUST_SEED = 8.0
WELCOME_RELIABILITY_SEED = 5.0
WELCOME_AFFINITY_SEED = 15.0


def daily_welcome_wagon(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Welcome up to `MAX_WELCOMES_PER_DAY` isolated living adults."""
    try:
        isolated = conn.execute(
            """
            SELECT a.id, a.name
            FROM agents a
            WHERE a.alive = 1 AND a.is_child = 0
              AND NOT EXISTS (
                  SELECT 1 FROM trust_scores t
                  WHERE t.a_id = a.id OR t.b_id = a.id
              )
            ORDER BY a.id DESC
            LIMIT ?
            """,
            (MAX_WELCOMES_PER_DAY,),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"welcomed": 0, "reason": "missing_tables"}

    if not isolated:
        return {"welcomed": 0, "reason": "none_isolated"}

    hosts = conn.execute(
        """
        SELECT a.id, a.name
        FROM agents a
        LEFT JOIN trust_scores t ON t.b_id = a.id AND t.trust >= 55.0
        WHERE a.alive = 1 AND a.is_child = 0
        GROUP BY a.id
        ORDER BY COUNT(t.a_id) DESC, COALESCE(a.standing, 0) DESC, a.id ASC
        LIMIT 5
        """
    ).fetchall()
    if not hosts:
        return {"welcomed": 0, "reason": "no_hosts"}

    welcomed = 0
    for idx, newc in enumerate(isolated):
        nid = int(newc["id"])
        host = hosts[idx % len(hosts)]
        hid = int(host["id"])
        if nid == hid:
            continue

        lo, hi = (nid, hid) if nid < hid else (hid, nid)
        conn.execute(
            """
            INSERT INTO relationships (a_id, b_id, familiarity, affinity, romance, label, interactions, last_met_tick)
            VALUES (?, ?, 10.0, ?, 0.0, 'acquaintance', 1, ?)
            ON CONFLICT(a_id, b_id) DO UPDATE SET
                familiarity = MIN(100.0, familiarity + 10.0),
                affinity = MIN(100.0, affinity + ?),
                interactions = interactions + 1,
                last_met_tick = excluded.last_met_tick
            """,
            (lo, hi, WELCOME_AFFINITY_SEED, day * TICKS_PER_DAY, WELCOME_AFFINITY_SEED),
        )
        trust_ledger.adjust_trust(
            conn, nid, hid, day,
            trust_delta=WELCOME_TRUST_SEED,
            reliability_delta=WELCOME_RELIABILITY_SEED,
            reason="welcome_wagon",
        )
        trust_ledger.adjust_trust(
            conn, hid, nid, day,
            trust_delta=WELCOME_TRUST_SEED - 2.0,
            reliability_delta=WELCOME_RELIABILITY_SEED - 1.0,
            reason="welcome_wagon",
        )
        emit(
            conn, day * TICKS_PER_DAY, "welcome_wagon",
            a=hid, b=nid, importance=NOTABLE,
            summary=f"{host['name']} welcomed {newc['name']} to town.",
        )
        welcomed += 1

    return {"welcomed": welcomed}

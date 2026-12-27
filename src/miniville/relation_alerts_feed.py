"""Unified Notable Relational Events Feed (v1.71).

Zero new tables, strictly bounded SQLite read-only query (`LIMIT <= 50`)
pulling recent relational lifecycle events from the existing `events` table
so dashboards, TV views, and the CLI share one consistent timeline.
"""
from __future__ import annotations

import sqlite3
from typing import Any

RELATIONAL_EVENT_KINDS: tuple[str, ...] = (
    "truce",
    "direct_apology",
    "quiet_forgiveness",
    "bond_milestone",
    "clique_gathering",
    "clique_exit",
    "clique_induction",
    "clique_friendship",
    "broker_mediation",
    "welcome_wagon",
    "mutual_aid",
    "alliance_gift",
    "neighbor_checkin",
    "rumor_pushback",
    "household_peace_talk",
)


def recent_relational_events(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    """Return up to `limit` newest relational events from `events`."""
    cap = max(1, min(limit, 50))
    placeholders = ",".join("?" for _ in RELATIONAL_EVENT_KINDS)
    try:
        rows = conn.execute(
            f"""
            SELECT id, tick, day, kind, importance, a_id, b_id, place_id, data
            FROM events
            WHERE kind IN ({placeholders})
            ORDER BY tick DESC, id DESC
            LIMIT ?
            """,
            (*RELATIONAL_EVENT_KINDS, cap),
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    return [dict(row) for row in rows]

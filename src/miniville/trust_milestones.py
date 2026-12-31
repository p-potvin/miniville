"""Mutual High-Trust Bond Milestones (v1.64, v5.35).

Bounded daily SQLite step (<= 3 milestones/day, zero in-memory graph):
records pairs whose mutual trust (`a -> b` and `b -> a`) both reach
>= 80.0 with zero grudge into `bond_milestones` (unique canonical pair)
so each deep friendship or lifelong bond celebrates once.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import NOTABLE, emit
from .timekeeper import TICKS_PER_DAY

MILESTONE_TRUST = 80.0
MAX_MILESTONES_PER_DAY = 3


def ensure_bond_milestones_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS bond_milestones (
            a_id      INTEGER NOT NULL REFERENCES agents(id),
            b_id      INTEGER NOT NULL REFERENCES agents(id),
            day       INTEGER NOT NULL,
            avg_trust REAL    NOT NULL,
            summary   TEXT    NOT NULL DEFAULT '',
            PRIMARY KEY (a_id, b_id)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_bond_milestones_day ON bond_milestones(day DESC)"
    )


def daily_bond_milestones(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Detect and record up to `MAX_MILESTONES_PER_DAY` mutual high-trust milestones."""
    ensure_bond_milestones_schema(conn)
    try:
        rows = conn.execute(
            """
            SELECT t1.a_id, t1.b_id,
                   a.name AS a_name, b.name AS b_name,
                   ROUND((t1.trust + t2.trust) / 2.0, 1) AS avg_trust
            FROM trust_scores t1
            JOIN trust_scores t2 ON t2.a_id = t1.b_id AND t2.b_id = t1.a_id
            JOIN agents a ON a.id = t1.a_id AND a.alive = 1
            JOIN agents b ON b.id = t1.b_id AND b.alive = 1
            WHERE t1.a_id < t1.b_id
              AND t1.trust >= ? AND t2.trust >= ?
              AND t1.grudge = 0 AND t2.grudge = 0
              AND NOT EXISTS (
                  SELECT 1 FROM bond_milestones bm
                  WHERE bm.a_id = t1.a_id AND bm.b_id = t1.b_id
              )
            ORDER BY avg_trust DESC
            LIMIT ?
            """,
            (MILESTONE_TRUST, MILESTONE_TRUST, MAX_MILESTONES_PER_DAY),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"recorded": 0, "reason": "missing_tables"}

    recorded = 0
    for row in rows:
        a_id, b_id = int(row["a_id"]), int(row["b_id"])
        summary = f"{row['a_name']} and {row['b_name']} reached a deep mutual trust bond ({row['avg_trust']})."
        conn.execute(
            "INSERT OR IGNORE INTO bond_milestones (a_id, b_id, day, avg_trust, summary) VALUES (?, ?, ?, ?, ?)",
            (a_id, b_id, day, float(row["avg_trust"]), summary),
        )
        try:
            from . import gossip
            gossip.ensure_gossip_schema(conn)
            conn.execute(
                """INSERT INTO gossip_items
                   (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
                   VALUES (?, ?, ?, 'positive', 2, 1.5, ?)""",
                (day, a_id, b_id, summary),
            )
        except Exception:
            pass
        emit(conn, day * TICKS_PER_DAY, "bond_milestone", a=a_id, b=b_id, importance=NOTABLE, summary=summary)
        recorded += 1

    return {"recorded": recorded}


def list_bond_milestones(conn: sqlite3.Connection, limit: int = 15) -> list[dict[str, Any]]:
    ensure_bond_milestones_schema(conn)
    rows = conn.execute(
        """
        SELECT bm.*, a.name AS a_name, b.name AS b_name
        FROM bond_milestones bm
        LEFT JOIN agents a ON a.id = bm.a_id
        LEFT JOIN agents b ON b.id = bm.b_id
        ORDER BY bm.day DESC, bm.avg_trust DESC
        LIMIT ?
        """,
        (max(1, min(limit, 50)),),
    ).fetchall()
    return [dict(row) for row in rows]


def milestones_headline(conn: sqlite3.Connection, limit: int = 15) -> str | None:
    """Return a concise observer headline for the latest mutual bond milestone."""
    items = list_bond_milestones(conn, limit=limit)
    if not items:
        return None
    top = items[0]
    return (
        f"Bond milestone: {top['a_name']} & {top['b_name']} "
        f"(avg trust {float(top['avg_trust']):.1f}, day {top['day']}; {len(items)} recorded)."
    )

"""Mutual-Friend Grudge Cooling (v1.72, v4.59).

Bounded daily SQLite step (<= 2 pairs/day, zero in-memory graph):
when two residents carry a mild grudge (`2.0 <= grudge <= 10.0`) and share
a trusted mutual friend (`trust >= 60.0`), social warmth around that friend
softens the grudge (-2.0), lifts trust (+1.0), and spreads a modest positive
`gossip_items` note crediting the mutual friend.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import MINOR, emit
from .timekeeper import TICKS_PER_DAY
from . import trust_ledger

MIN_GRUDGE = 2.0
MAX_GRUDGE = 10.0
FRIEND_MIN_TRUST = 60.0
MAX_COOLINGS_PER_DAY = 2


def daily_mutual_friend_cooling(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Cool up to `MAX_COOLINGS_PER_DAY` mild grudges buffered by a mutual friend."""
    try:
        rows = conn.execute(
            """
            SELECT t.a_id, t.b_id, mf.b_id AS friend_id,
                   a.name AS a_name, b.name AS b_name, f.name AS f_name
            FROM trust_scores t
            JOIN trust_scores mf ON mf.a_id = t.a_id AND mf.trust >= ? AND mf.b_id != t.b_id
            JOIN trust_scores bf ON bf.a_id = t.b_id AND bf.b_id = mf.b_id AND bf.trust >= ?
            JOIN agents a ON a.id = t.a_id AND a.alive = 1
            JOIN agents b ON b.id = t.b_id AND b.alive = 1
            JOIN agents f ON f.id = mf.b_id AND f.alive = 1
            WHERE t.grudge >= ? AND t.grudge <= ?
            ORDER BY t.grudge DESC
            LIMIT ?
            """,
            (FRIEND_MIN_TRUST, FRIEND_MIN_TRUST, MIN_GRUDGE, MAX_GRUDGE, MAX_COOLINGS_PER_DAY),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"cooled": 0, "reason": "missing_tables"}

    cooled = 0
    for row in rows:
        a_id, b_id, friend_id = int(row["a_id"]), int(row["b_id"]), int(row["friend_id"])
        trust_ledger.adjust_trust(
            conn, a_id, b_id, day,
            trust_delta=1.0, grudge_delta=-2.0, reason="mutual_friend_cooling",
        )
        try:
            from . import gossip
            gossip.ensure_gossip_schema(conn)
            conn.execute(
                """INSERT INTO gossip_items
                   (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
                   VALUES (?, ?, ?, 'positive', 1, 1.0, ?)""",
                (
                    day,
                    a_id,
                    friend_id,
                    f"{row['f_name']} eased tension between {row['a_name']} and {row['b_name']}",
                ),
            )
        except Exception:
            pass
        emit(
            conn, day * TICKS_PER_DAY, "mutual_friend_cooling",
            a=a_id, b=b_id, importance=MINOR,
            summary=f"Mutual friend {row['f_name']} eased tension between {row['a_name']} and {row['b_name']}.",
        )
        cooled += 1

    return {"cooled": cooled}

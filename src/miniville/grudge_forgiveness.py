"""Time-Healed Forgiveness for Mild Lingering Grudges (v1.43).

Bounded daily SQLite step (<= 5 pairs/day, zero in-memory graph):
if a mild grudge (`0 < grudge <= 4.0`) has gone untouched for >= 14 days,
it quietly fades to 0 and restores a small measure of trust (+1.5) so minor
old slights do not remain permanently frozen in `trust_scores`.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import MINOR, emit
from .timekeeper import TICKS_PER_DAY

MAX_GRUDGE_FOR_FORGIVENESS = 4.0
QUIET_DAYS = 14
MAX_FORGIVEN_PER_DAY = 5
TRUST_RECOVERY = 1.5


def daily_quiet_forgiveness(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Let up to `MAX_FORGIVEN_PER_DAY` mild, aged grudges fade away cleanly."""
    try:
        rows = conn.execute(
            """
            SELECT a_id, b_id, grudge, trust
            FROM trust_scores
            WHERE grudge > 0 AND grudge <= ?
              AND last_updated_day <= ?
            ORDER BY last_updated_day ASC, grudge ASC
            LIMIT ?
            """,
            (MAX_GRUDGE_FOR_FORGIVENESS, day - QUIET_DAYS, MAX_FORGIVEN_PER_DAY),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"forgiven": 0, "reason": "missing_table"}

    if not rows:
        return {"forgiven": 0}

    forgiven = 0
    for row in rows:
        a_id, b_id = int(row["a_id"]), int(row["b_id"])
        conn.execute(
            """
            UPDATE trust_scores
            SET grudge = 0.0,
                trust = MIN(100.0, trust + ?),
                last_updated_day = ?,
                reason = 'quiet_forgiveness'
            WHERE a_id = ? AND b_id = ?
            """,
            (TRUST_RECOVERY, day, a_id, b_id),
        )
        emit(
            conn, day * TICKS_PER_DAY, "quiet_forgiveness",
            a=a_id, b=b_id, importance=MINOR,
            summary=f"An old minor grudge faded quietly after {QUIET_DAYS}+ calm days.",
        )
        forgiven += 1

    return {"forgiven": forgiven}

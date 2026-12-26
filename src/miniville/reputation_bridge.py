"""Trust-to-Standing Reputation Bridge (v1.15).

Gently reconciles town-wide `agents.standing` with actual lived interpersonal
`trust_scores` using a strictly bounded daily SQLite aggregation (no in-memory
graph, <= 40 residents touched per day). High average incoming trust nudges
standing slightly upward; heavy incoming grudges pull it slightly downward.
"""
from __future__ import annotations

import sqlite3
from typing import Any

MAX_AGENTS_PER_DAY = 40
HIGH_TRUST_THRESHOLD = 65.0
HIGH_GRUDGE_THRESHOLD = 12.0
STANDING_STEP_UP = 1.0
STANDING_STEP_DOWN = -1.0


def daily_reputation_sync(conn: sqlite3.Connection, day: int, seed: str = "") -> dict[str, Any]:
    """Update `agents.standing` from bounded incoming trust/grudge aggregates."""
    try:
        rows = conn.execute(
            """
            SELECT t.b_id AS agent_id,
                   AVG(t.trust) AS avg_trust,
                   AVG(t.grudge) AS avg_grudge,
                   COUNT(*) AS raters
            FROM trust_scores t
            JOIN agents a ON a.id = t.b_id AND a.alive = 1 AND a.is_child = 0
            WHERE t.last_updated_day >= ?
            GROUP BY t.b_id
            ORDER BY MAX(t.last_updated_day) DESC, raters DESC
            LIMIT ?
            """,
            (max(0, day - 7), MAX_AGENTS_PER_DAY),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"updated": 0, "lifted": 0, "lowered": 0}

    lifted = 0
    lowered = 0
    for row in rows:
        agent_id = int(row["agent_id"])
        avg_trust = float(row["avg_trust"])
        avg_grudge = float(row["avg_grudge"])
        delta = 0.0
        if avg_grudge >= HIGH_GRUDGE_THRESHOLD:
            delta = STANDING_STEP_DOWN
            lowered += 1
        elif avg_trust >= HIGH_TRUST_THRESHOLD:
            delta = STANDING_STEP_UP
            lifted += 1
        if delta != 0.0:
            conn.execute(
                "UPDATE agents SET standing = MAX(-100, MIN(100, COALESCE(standing, 0) + ?)) WHERE id = ?",
                (delta, agent_id),
            )

    return {"updated": lifted + lowered, "lifted": lifted, "lowered": lowered}

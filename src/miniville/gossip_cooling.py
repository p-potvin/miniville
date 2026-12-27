"""Aged Low-Reach Gossip Pruning (v1.61).

Bounded daily SQLite step (<= 30 rows/day): trims very old, low-impact
`gossip_items` (older than 60 days with `reach_count <= 1`) so disk and
index footprints remain compact across multi-decade simulations.
"""
from __future__ import annotations

import sqlite3
from typing import Any

MAX_AGE_DAYS = 60
MAX_REACH = 1
MAX_PRUNE_PER_DAY = 30


def prune_stale_gossip(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Delete up to `MAX_PRUNE_PER_DAY` aged low-reach gossip rows."""
    cutoff = day - MAX_AGE_DAYS
    if cutoff <= 0:
        return {"pruned": 0}
    try:
        ids = [
            int(r["id"])
            for r in conn.execute(
                """
                SELECT id FROM gossip_items
                WHERE day < ? AND reach_count <= ?
                ORDER BY day ASC, id ASC
                LIMIT ?
                """,
                (cutoff, MAX_REACH, MAX_PRUNE_PER_DAY),
            ).fetchall()
        ]
    except sqlite3.OperationalError:
        return {"pruned": 0, "reason": "missing_table"}

    if not ids:
        return {"pruned": 0}

    placeholders = ",".join("?" for _ in ids)
    conn.execute(f"DELETE FROM gossip_items WHERE id IN ({placeholders})", tuple(ids))
    return {"pruned": len(ids)}

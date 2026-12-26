"""Bounded SQLite Relation Hygiene & Pruning (v1.19).

Keeps relational tables lean and fast over multi-decade simulations so
RAM and disk usage stay minimal:
- Removes stale near-neutral `trust_scores` rows (trust/reliability ~50, grudge 0,
  untouched for >= 90 days), capped to 200 rows per run.
- Trims old `gossip_items` (> 180 days), capped to 200 rows per run.
- Runs on a 30-day cadence unless `force=True`.
"""
from __future__ import annotations

import sqlite3
from typing import Any

CADENCE_DAYS = 30
TRUST_STALE_DAYS = 90
GOSSIP_MAX_AGE_DAYS = 180
MAX_ROWS_PER_TABLE = 200
_LAST_PRUNE_META_KEY = "relations_last_prune_day"


def _get_last_prune_day(conn: sqlite3.Connection) -> int | None:
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (_LAST_PRUNE_META_KEY,)).fetchone()
        return int(row["value"]) if row and row["value"] is not None else None
    except (sqlite3.OperationalError, ValueError):
        return None


def _set_last_prune_day(conn: sqlite3.Connection, day: int) -> None:
    try:
        conn.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (_LAST_PRUNE_META_KEY, str(day)),
        )
    except sqlite3.OperationalError:
        pass


def prune_relations(conn: sqlite3.Connection, day: int, force: bool = False) -> dict[str, Any]:
    """Prune stale near-neutral trust rows and aged gossip items with strict caps."""
    if not force:
        last = _get_last_prune_day(conn)
        if last is not None and (day - last) < CADENCE_DAYS:
            return {"pruned": False, "reason": "cooldown", "trust_removed": 0, "gossip_removed": 0}

    trust_removed = 0
    try:
        cur = conn.execute(
            """
            DELETE FROM trust_scores
            WHERE rowid IN (
                SELECT rowid FROM trust_scores
                WHERE grudge = 0
                  AND trust BETWEEN 49.0 AND 51.0
                  AND reliability BETWEEN 49.0 AND 51.0
                  AND last_updated_day <= ?
                LIMIT ?
            )
            """,
            (day - TRUST_STALE_DAYS, MAX_ROWS_PER_TABLE),
        )
        trust_removed = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
    except sqlite3.OperationalError:
        pass

    gossip_removed = 0
    try:
        cur = conn.execute(
            """
            DELETE FROM gossip_items
            WHERE id IN (
                SELECT id FROM gossip_items
                WHERE day <= ?
                ORDER BY day ASC
                LIMIT ?
            )
            """,
            (day - GOSSIP_MAX_AGE_DAYS, MAX_ROWS_PER_TABLE),
        )
        gossip_removed = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
    except sqlite3.OperationalError:
        pass

    _set_last_prune_day(conn, day)
    return {
        "pruned": True,
        "trust_removed": trust_removed,
        "gossip_removed": gossip_removed,
    }

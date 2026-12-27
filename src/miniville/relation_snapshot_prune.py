"""Bounded Retention for Historical Clique & Alliance Snapshots (v1.63).

Keeps SQLite disk and index sizes small across multi-decade runs by keeping
only the most recent `KEEP_SNAPSHOTS` distinct snapshot days in
`social_cliques` (plus matching `clique_members`) and `household_alliances`.
"""
from __future__ import annotations

import sqlite3
from typing import Any

KEEP_SNAPSHOTS = 6


def prune_old_snapshots(conn: sqlite3.Connection, keep: int = KEEP_SNAPSHOTS) -> dict[str, Any]:
    """Prune old snapshot days beyond the newest `keep` distinct days."""
    keep_n = max(1, keep)
    cliques_pruned = 0
    alliances_pruned = 0

    try:
        days = [
            int(r["day"])
            for r in conn.execute(
                "SELECT DISTINCT day FROM social_cliques ORDER BY day DESC LIMIT ?",
                (keep_n,),
            ).fetchall()
        ]
        if len(days) == keep_n:
            cutoff = min(days)
            old_ids = [
                int(r["id"])
                for r in conn.execute(
                    "SELECT id FROM social_cliques WHERE day < ? LIMIT 50",
                    (cutoff,),
                ).fetchall()
            ]
            if old_ids:
                ph = ",".join("?" for _ in old_ids)
                conn.execute(f"DELETE FROM clique_members WHERE clique_id IN ({ph})", tuple(old_ids))
                conn.execute(f"DELETE FROM social_cliques WHERE id IN ({ph})", tuple(old_ids))
                cliques_pruned = len(old_ids)
    except sqlite3.OperationalError:
        pass

    try:
        adays = [
            int(r["day"])
            for r in conn.execute(
                "SELECT DISTINCT day FROM household_alliances ORDER BY day DESC LIMIT ?",
                (keep_n,),
            ).fetchall()
        ]
        if len(adays) == keep_n:
            acutoff = min(adays)
            cur = conn.execute("DELETE FROM household_alliances WHERE day < ?", (acutoff,))
            alliances_pruned = int(cur.rowcount or 0)
    except sqlite3.OperationalError:
        pass

    return {"cliques_pruned": cliques_pruned, "alliances_pruned": alliances_pruned}

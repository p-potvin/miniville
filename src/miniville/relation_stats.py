"""Compact Relational Table Row-Count Overview (v1.73).

Zero new tables, returns exact row counts for each relational SQLite table
so operators can monitor footprint and verify pruning keeps tables bounded.
"""
from __future__ import annotations

import sqlite3
from typing import Any

RELATIONAL_TABLES: tuple[str, ...] = (
    "relationships",
    "trust_scores",
    "social_cliques",
    "clique_members",
    "clique_gatherings",
    "gossip_items",
    "reconciliation_truces",
    "household_alliances",
    "household_gifts",
    "mutual_aid_events",
    "bond_milestones",
    "social_health_log",
    "civic_guarantees",
    "court_cases",
    "boycotts",
    "hardship_events",
)


def relational_table_counts(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return exact row counts for all relational SQLite tables."""
    counts: dict[str, int] = {}
    for tbl in RELATIONAL_TABLES:
        try:
            row = conn.execute(f"SELECT COUNT(*) AS n FROM {tbl}").fetchone()
            counts[tbl] = int(row["n"]) if row else 0
        except sqlite3.OperationalError:
            counts[tbl] = 0
    return {"total_rows": sum(counts.values()), "tables": counts}

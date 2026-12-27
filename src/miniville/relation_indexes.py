"""Idempotent Composite Indexes for Low-RAM Relational Queries (v1.35).

Creates lightweight SQLite covering indexes for hot relational lookups so
bounded `LIMIT` queries stay fast (index seeks, zero full-table scans) as
simulation histories grow across decades.
"""
from __future__ import annotations

import sqlite3
from typing import Any

_INDEX_DDL: tuple[tuple[str, str], ...] = (
    ("idx_trust_scores_b_trust", "CREATE INDEX IF NOT EXISTS idx_trust_scores_b_trust ON trust_scores(b_id, trust DESC)"),
    ("idx_trust_scores_grudge", "CREATE INDEX IF NOT EXISTS idx_trust_scores_grudge ON trust_scores(grudge DESC)"),
    ("idx_trust_scores_updated", "CREATE INDEX IF NOT EXISTS idx_trust_scores_updated ON trust_scores(last_updated_day DESC)"),
    ("idx_relationships_aff", "CREATE INDEX IF NOT EXISTS idx_relationships_aff ON relationships(affinity DESC)"),
    ("idx_clique_members_agent", "CREATE INDEX IF NOT EXISTS idx_clique_members_agent ON clique_members(agent_id, clique_id)"),
    ("idx_clique_members_clique", "CREATE INDEX IF NOT EXISTS idx_clique_members_clique ON clique_members(clique_id)"),
)


def ensure_relation_indexes(conn: sqlite3.Connection) -> dict[str, Any]:
    """Ensure all relational performance indexes exist; safe on partial schemas."""
    created = 0
    skipped = 0
    for _name, ddl in _INDEX_DDL:
        try:
            conn.execute(ddl)
            created += 1
        except sqlite3.OperationalError:
            skipped += 1
    return {"checked": len(_INDEX_DDL), "applied": created, "skipped": skipped}

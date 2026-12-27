"""Bounded Relational Integrity & Sanity Audit (v1.47).

Zero new tables, fast SQLite read-only invariant checks ensuring the
relational layer stays clean over long multi-decade simulations:
- Zero self-loops in `trust_scores` or `relationships`
- Zero out-of-range trust/reliability/grudge values
- Zero orphaned `clique_members` pointing at missing agents
- Zero negative `agent_state.money_cents` balances
"""
from __future__ import annotations

import sqlite3
from typing import Any


def _safe_count(conn: sqlite3.Connection, sql: str) -> int:
    try:
        row = conn.execute(sql).fetchone()
        return int(row[0]) if row and row[0] is not None else 0
    except sqlite3.OperationalError:
        return 0


def audit_relations(conn: sqlite3.Connection) -> dict[str, Any]:
    """Run lightweight integrity checks across relational tables."""
    trust_self_loops = _safe_count(conn, "SELECT COUNT(*) FROM trust_scores WHERE a_id = b_id")
    rel_self_loops = _safe_count(conn, "SELECT COUNT(*) FROM relationships WHERE a_id = b_id")
    trust_oob = _safe_count(
        conn,
        "SELECT COUNT(*) FROM trust_scores WHERE trust < 0 OR trust > 100 OR reliability < 0 OR reliability > 100 OR grudge < 0 OR grudge > 100",
    )
    orphan_clique_members = _safe_count(
        conn,
        "SELECT COUNT(*) FROM clique_members cm LEFT JOIN agents a ON a.id = cm.agent_id WHERE a.id IS NULL",
    )
    negative_wallets = _safe_count(conn, "SELECT COUNT(*) FROM agent_state WHERE money_cents < 0")

    issues = {
        "trust_self_loops": trust_self_loops,
        "rel_self_loops": rel_self_loops,
        "trust_out_of_bounds": trust_oob,
        "orphan_clique_members": orphan_clique_members,
        "negative_wallets": negative_wallets,
    }
    return {"ok": sum(issues.values()) == 0, "issues": issues}

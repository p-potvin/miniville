"""Compact JSON Snapshot Export for Relational Systems (v1.28).

Zero new tables, strictly `LIMIT`-bounded read-only export that produces a
self-contained JSON-serializable snapshot of Miniville's relational state
for dashboards, backups, or debugging—without loading raw full-history tables.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from . import (
    clique_rivalry,
    coalitions,
    gossip,
    household_ties,
    neighbor_aid,
    reconciliation,
    relation_alerts,
    relation_health,
    trust_history,
)


def build_relation_snapshot(conn: sqlite3.Connection, limit: int = 20) -> dict[str, Any]:
    """Assemble a compact, JSON-serializable snapshot of relational state."""
    return {
        "health": relation_health.social_health_metrics(conn),
        "history": trust_history.history_summary(conn, limit=min(limit * 2, 90)),
        "storylines": relation_alerts.relation_storylines(conn),
        "coalitions": coalitions.list_cliques(conn, limit=limit),
        "household_alliances": household_ties.list_alliances(conn, limit=min(limit, 12)),
        "clique_rivalries": clique_rivalry.list_clique_rivalries(conn, limit=min(limit, 10)),
        "recent_gossip": gossip.list_gossip(conn, limit=limit),
        "recent_truces": reconciliation.list_truces(conn, limit=limit),
        "recent_mutual_aid": neighbor_aid.list_mutual_aid(conn, limit=limit),
    }


def write_relation_snapshot(conn: sqlite3.Connection, out_path: str | Path, limit: int = 20) -> Path:
    """Write the compact relational snapshot JSON to `out_path`."""
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = build_relation_snapshot(conn, limit=limit)
    dest.write_text(json.dumps(data, indent=2))
    return dest

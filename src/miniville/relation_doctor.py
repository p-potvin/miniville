"""One-Shot Relational Diagnostics & Health Check (v1.69).

Zero new tables, composes the existing lightweight SQLite diagnostics
(`relation_indexes`, `relation_audit`, `relation_benchmark`, `relation_trends`)
into one compact report for API and CLI checks.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from . import relation_audit, relation_benchmark, relation_indexes, relation_trends


def run_relation_doctor(conn: sqlite3.Connection, apply_indexes: bool = True) -> dict[str, Any]:
    """Run relational health checks and return a single compact diagnostic payload."""
    indexes = relation_indexes.ensure_relation_indexes(conn) if apply_indexes else None
    audit = relation_audit.audit_relations(conn)
    bench = relation_benchmark.run_relation_benchmark(conn)
    trend = relation_trends.compute_relation_trend(conn, window_days=14)
    return {
        "ok": bool(audit["ok"]),
        "indexes": indexes,
        "audit": audit,
        "benchmark": bench,
        "trend": trend,
    }

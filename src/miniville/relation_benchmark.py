"""Lightweight Relational Query Latency Check (v1.51).

Zero new tables, measures wall-clock latency (in milliseconds) of key bounded
SQLite relational read paths so performance stays snappy over long runs.
"""
from __future__ import annotations

import sqlite3
import time
from typing import Any

from . import coalitions, relation_health, trust_ledger, trust_reciprocity


def run_relation_benchmark(conn: sqlite3.Connection) -> dict[str, Any]:
    """Time key bounded relational queries and return millisecond timings."""
    checks = (
        ("trust_summary", lambda: trust_ledger.trust_summary(conn)),
        ("list_cliques", lambda: coalitions.list_cliques(conn, limit=15)),
        ("social_health", lambda: relation_health.social_health_metrics(conn)),
        ("trust_asymmetries", lambda: trust_reciprocity.find_trust_asymmetries(conn, limit=10)),
    )
    timings_ms: dict[str, float] = {}
    for name, fn in checks:
        t0 = time.perf_counter()
        fn()
        timings_ms[name] = round((time.perf_counter() - t0) * 1000.0, 3)

    return {
        "total_ms": round(sum(timings_ms.values()), 3),
        "timings_ms": timings_ms,
    }

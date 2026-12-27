"""Tests for Lightweight Relational Query Latency Check (v1.51)."""
from __future__ import annotations

from miniville import db as dbmod, relation_benchmark


def test_run_relation_benchmark_returns_timings(tmp_path):
    p = tmp_path / "rb.db"
    c = dbmod.connect(p)
    res = relation_benchmark.run_relation_benchmark(c)
    assert res["total_ms"] >= 0.0
    for key in ("trust_summary", "list_cliques", "social_health", "trust_asymmetries"):
        assert key in res["timings_ms"]
        assert res["timings_ms"][key] >= 0.0
    c.close()

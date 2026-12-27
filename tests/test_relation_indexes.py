"""Tests for idempotent composite relational SQLite indexes (v1.35)."""
from __future__ import annotations

from miniville import db as dbmod, relation_indexes


def test_ensure_relation_indexes_creates_covering_indexes(tmp_path):
    p = tmp_path / "ri.db"
    c = dbmod.connect(p)
    res = relation_indexes.ensure_relation_indexes(c)
    assert res["applied"] == 6
    assert res["skipped"] == 0
    names = {
        r["name"]
        for r in c.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
    }
    assert "idx_trust_scores_b_trust" in names
    assert "idx_trust_scores_grudge" in names
    assert "idx_relationships_aff" in names
    c.close()

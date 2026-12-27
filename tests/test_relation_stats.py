"""Tests for Compact Relational Table Row-Count Overview (v1.73)."""
from __future__ import annotations

from miniville import db as dbmod, relation_stats


def test_relational_table_counts_returns_all_tables(tmp_path):
    p = tmp_path / "rs.db"
    c = dbmod.connect(p)
    res = relation_stats.relational_table_counts(c)
    assert res["total_rows"] >= 0
    assert "trust_scores" in res["tables"]
    assert "social_cliques" in res["tables"]
    assert "bond_milestones" in res["tables"]
    c.close()

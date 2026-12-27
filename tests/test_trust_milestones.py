"""Tests for Mutual High-Trust Bond Milestones (v1.64)."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_milestones


def test_bond_milestone_fires_once_per_mutual_high_trust_pair(tmp_path):
    p = tmp_path / "tm.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    a = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 31, 'M', 1, 0)")
    b = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    trust_ledger.adjust_trust(c, a, b, day=5, trust_delta=35.0, reason="loyal")
    trust_ledger.adjust_trust(c, b, a, day=5, trust_delta=32.0, reason="loyal")
    c.commit()

    res1 = trust_milestones.daily_bond_milestones(c, day=6)
    assert res1["recorded"] == 1
    res2 = trust_milestones.daily_bond_milestones(c, day=7)
    assert res2["recorded"] == 0
    items = trust_milestones.list_bond_milestones(c, limit=5)
    assert len(items) == 1 and items[0]["avg_trust"] == 83.5
    c.close()

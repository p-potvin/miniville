"""Tests for Asymmetric Trust & Betrayal Risk Detector (v1.44)."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_reciprocity


def test_find_trust_asymmetries_surfaces_one_sided_bond(tmp_path):
    p = tmp_path / "tr.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    a = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 31, 'M', 1, 0)")
    b = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=25.0, reason="idolizes")
    trust_ledger.adjust_trust(c, b, a, day=1, trust_delta=-10.0, grudge_delta=8.0, reason="resentment")
    c.commit()

    gaps = trust_reciprocity.find_trust_asymmetries(c, limit=5)
    assert len(gaps) == 1
    assert gaps[0]["truster_name"] == "Alice"
    assert gaps[0]["target_name"] == "Bob"
    assert gaps[0]["trust_gap"] == 35.0
    assert gaps[0]["b_grudge"] == 8.0
    c.close()

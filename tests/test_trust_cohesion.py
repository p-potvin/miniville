"""Tests for SQLite trust_cohesion town pulse helper (v2.47)."""
from __future__ import annotations

from miniville import db as dbmod, trust_cohesion, trust_ledger


def test_town_cohesion_handles_empty_and_populated_db(tmp_path):
    p = tmp_path / "tcoh.db"
    c = dbmod.connect(p)
    empty = trust_cohesion.town_cohesion(c)
    assert empty["living_pairs"] == 0
    assert empty["cohesion_score"] == 50.0

    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=2, trust_delta=20.0, reliability_delta=10.0, reason="favor")
    trust_ledger.adjust_trust(c, 2, 1, day=2, trust_delta=-10.0, grudge_delta=10.0, reason="spite")
    c.commit()

    res = trust_cohesion.town_cohesion(c)
    assert res["living_pairs"] == 2
    assert res["high_trust_share"] == 0.5
    assert res["grudge_share"] == 0.5
    assert 0.0 <= res["cohesion_score"] <= 100.0
    c.close()

"""Tests for bounded trust_reliability ranking helper (v2.31)."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_reliability


def test_reliability_rankings_orders_most_and_least_reliable(tmp_path):
    p = tmp_path / "trel.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 2, day=2, reliability_delta=18.0, reason="home_renovation")
    trust_ledger.adjust_trust(c, 1, 3, day=2, reliability_delta=-14.0, reason="missed_shift")
    c.commit()

    res = trust_reliability.reliability_rankings(c, limit=5)
    assert res["most_reliable"][0]["name"] == "Bob"
    assert res["least_reliable"][0]["name"] == "Carol"
    c.close()

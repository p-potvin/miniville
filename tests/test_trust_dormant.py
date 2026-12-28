"""Tests for bounded trust_dormant helper (v2.63)."""
from __future__ import annotations

from miniville import db as dbmod, trust_dormant, trust_ledger


def test_dormant_ties_filters_by_idle_days_and_orders_oldest_first(tmp_path):
    p = tmp_path / "tdorm.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 2, day=2, trust_delta=20.0, reason="old_friend")
    trust_ledger.adjust_trust(c, 1, 3, day=28, trust_delta=10.0, reason="recent_chat")
    c.commit()

    rows = trust_dormant.dormant_ties(c, current_day=30, min_age_days=14, limit=10)
    assert len(rows) == 1
    assert rows[0]["a_name"] == "Alice"
    assert rows[0]["b_name"] == "Bob"
    assert rows[0]["days_idle"] == 28
    c.close()

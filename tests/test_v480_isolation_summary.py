"""Tests for v4.80 isolation_summary in trust_isolated."""
from __future__ import annotations

from miniville import db as dbmod, trust_isolated, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_isolation_summary_counts_zero_allies(tmp_path):
    p = tmp_path / "iso_v480.db"
    c = dbmod.connect(p)
    lonely = _add_adult(c, "Lonely")
    popular = _add_adult(c, "Popular")
    friend = _add_adult(c, "Friend")
    trust_ledger.adjust_trust(c, friend, popular, day=1, trust_delta=20.0, reason="bond")
    trust_ledger.adjust_trust(c, friend, lonely, day=1, trust_delta=-10.0, grudge_delta=12.0, reason="spat")
    c.commit()

    summ = trust_isolated.isolation_summary(c, limit=10)
    assert summ["total_checked"] == 3
    assert summ["zero_ally_count"] == 2  # Lonely and Friend have 0 incoming trusted allies
    assert summ["most_isolated"]["name"] == "Lonely"
    assert summ["most_isolated"]["ally_count"] == 0
    assert summ["most_isolated"]["rival_count"] == 1
    c.close()

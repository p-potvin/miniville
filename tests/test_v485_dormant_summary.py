"""Tests for v4.85 dormant_summary in trust_dormant."""
from __future__ import annotations

from miniville import db as dbmod, trust_dormant, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_dormant_summary_counts_grudge_ties(tmp_path):
    p = tmp_path / "td_v485.db"
    c = dbmod.connect(p)
    a, b, f = _add_adult(c, "A"), _add_adult(c, "B"), _add_adult(c, "F")
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-10.0, grudge_delta=8.0, reason="old_feud")
    trust_ledger.adjust_trust(c, a, f, day=5, trust_delta=15.0, reason="old_friend")
    trust_ledger.adjust_trust(c, b, f, day=30, trust_delta=10.0, reason="recent")
    c.commit()

    summ = trust_dormant.dormant_summary(c, current_day=30, min_age_days=14, limit=10)
    assert summ["total"] == 2
    assert summ["with_grudge_count"] == 1
    assert summ["oldest_tie"]["a_name"] == "A" and summ["oldest_tie"]["b_name"] == "B"
    assert summ["oldest_tie"]["days_idle"] == 29
    c.close()

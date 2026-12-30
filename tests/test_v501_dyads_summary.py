"""Tests for v5.01 dyads_summary in trust_dyads."""
from __future__ import annotations

from miniville import db as dbmod, trust_dyads, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_dyads_summary_filters_active_rivalries(tmp_path):
    p = tmp_path / "tdy_v501.db"
    c = dbmod.connect(p)
    a, b, x, y = _add_adult(c, "A"), _add_adult(c, "B"), _add_adult(c, "X"), _add_adult(c, "Y")
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=30.0, reason="bond")
    trust_ledger.adjust_trust(c, b, a, day=1, trust_delta=30.0, reason="bond")
    trust_ledger.adjust_trust(c, x, y, day=1, trust_delta=-15.0, grudge_delta=15.0, reason="feud")
    trust_ledger.adjust_trust(c, y, x, day=1, trust_delta=-15.0, grudge_delta=15.0, reason="feud")
    c.commit()

    summ = trust_dyads.dyads_summary(c, limit=10)
    assert summ["bond_count"] == 2
    assert summ["rivalry_count"] == 1
    assert summ["top_bond"]["a_name"] == "A" and summ["top_bond"]["b_name"] == "B"
    assert summ["hottest_rivalry"]["a_name"] == "X" and summ["hottest_rivalry"]["b_name"] == "Y"
    c.close()

"""Tests for v4.96 reach_summary in trust_reach."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_reach


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_reach_summary_highlights_top_connector(tmp_path):
    p = tmp_path / "tr_reach.db"
    c = dbmod.connect(p)
    hub, a, b, d = _add_adult(c, "Hub"), _add_adult(c, "A"), _add_adult(c, "B"), _add_adult(c, "D")
    trust_ledger.adjust_trust(c, hub, a, day=1, trust_delta=15.0, reason="ally")
    trust_ledger.adjust_trust(c, hub, b, day=1, trust_delta=15.0, reason="ally")
    trust_ledger.adjust_trust(c, a, d, day=1, trust_delta=15.0, reason="ally")
    c.commit()

    summ = trust_reach.reach_summary(c, limit=10)
    assert summ["total"] == 2
    assert summ["top_connector"]["name"] == "Hub"
    assert summ["top_connector"]["ally_count"] == 2
    assert summ["avg_allies"] == 1.5
    c.close()

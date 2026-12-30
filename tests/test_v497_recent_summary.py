"""Tests for v4.97 recent_changes_summary in trust_recent."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_recent


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_recent_changes_summary_counts_grudge_events(tmp_path):
    p = tmp_path / "tr_rec.db"
    c = dbmod.connect(p)
    a, b, d = _add_adult(c, "A"), _add_adult(c, "B"), _add_adult(c, "D")
    trust_ledger.adjust_trust(c, a, b, day=3, trust_delta=-10.0, grudge_delta=8.0, reason="spat")
    trust_ledger.adjust_trust(c, a, d, day=5, trust_delta=12.0, reason="favor")
    c.commit()

    summ = trust_recent.recent_changes_summary(c, limit=10)
    assert summ["total"] == 2
    assert summ["grudge_events"] == 1
    assert summ["latest_day"] == 5
    c.close()

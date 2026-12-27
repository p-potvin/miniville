"""Tests for bounded trust_recent query helper (v2.19)."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_recent


def test_recent_trust_changes_filters_by_day_and_limit(tmp_path):
    p = tmp_path / "trc.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 2, day=2, trust_delta=4.0, reason="pet_playdate")
    trust_ledger.adjust_trust(c, 2, 3, day=9, trust_delta=-6.0, grudge_delta=5.0, reason="promotion_rivalry")
    trust_ledger.adjust_trust(c, 3, 1, day=12, trust_delta=10.0, reason="youth_mentoring")
    c.commit()

    rows = trust_recent.recent_trust_changes(c, limit=5, min_day=5)
    assert [r["day"] for r in rows] == [12, 9]
    assert rows[0]["reason"] == "youth_mentoring"
    assert len(trust_recent.recent_trust_changes(c, limit=1)) == 1
    c.close()

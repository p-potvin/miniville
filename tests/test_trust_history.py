"""Tests for Daily Social Health Snapshots (v1.24)."""
from __future__ import annotations

from miniville import db as dbmod, trust_history, trust_ledger


def test_trust_history_records_and_computes_delta(tmp_path):
    p = tmp_path / "th.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("A", "B"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b = ids

    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-10, grudge_delta=15, reason="slander")
    trust_history.record_daily_snapshot(c, day=1)

    trust_ledger.adjust_trust(c, a, b, day=2, trust_delta=25, grudge_delta=-15, reason="truce")
    trust_history.record_daily_snapshot(c, day=2)
    c.commit()

    summ = trust_history.history_summary(c, limit=10)
    assert summ["days_recorded"] == 2
    assert summ["series"][0]["day"] == 1
    assert summ["series"][1]["day"] == 2
    assert summ["delta_cohesion"] > 0.0
    c.close()

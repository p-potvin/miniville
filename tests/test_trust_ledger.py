"""Tests for directed trust, reliability & grudge decay ledger (v1.04)."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger


def test_trust_adjustment_and_grudge_decay(tmp_path):
    p = tmp_path / "tl.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob"):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)",
            (nm,),
        )
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b = ids

    res = trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=12.0, reliability_delta=8.0, grudge_delta=10.0, reason="favor")
    assert res["updated"] is True
    assert res["trust"] == 62.0
    assert res["reliability"] == 58.0
    assert res["grudge"] == 10.0

    # Asymmetric: b -> a is unaffected until explicitly updated
    summ = trust_ledger.trust_summary(c)
    assert summ["total_pairs"] == 1
    assert summ["active_grudges"] == 1

    # Decay on a later day lowers grudge cleanly
    sync = trust_ledger.daily_trust_sync(c, day=2)
    assert sync["decayed"] == 1
    row = c.execute("SELECT grudge FROM trust_scores WHERE a_id = ? AND b_id = ?", (a, b)).fetchone()
    assert row["grudge"] == 8.5
    c.close()

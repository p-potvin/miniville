"""Tests for Mutual-Friend Grudge Cooling (v1.72)."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_recovery_boost


def test_mutual_friend_cools_mild_grudge(tmp_path):
    p = tmp_path / "trb.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob", "Friend"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, f = ids

    trust_ledger.adjust_trust(c, a, f, day=1, trust_delta=15.0, reason="friend")
    trust_ledger.adjust_trust(c, b, f, day=1, trust_delta=15.0, reason="friend")
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-5.0, grudge_delta=6.0, reason="snub")
    c.commit()

    res = trust_recovery_boost.daily_mutual_friend_cooling(c, day=2)
    assert res["cooled"] == 1
    row = c.execute("SELECT grudge, trust FROM trust_scores WHERE a_id=? AND b_id=?", (a, b)).fetchone()
    assert row["grudge"] == 4.0 and row["trust"] == 46.0
    c.close()

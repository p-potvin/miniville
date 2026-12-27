"""Tests for Gradual Trust Normalization (v1.53)."""
from __future__ import annotations

from miniville import db as dbmod, trust_decay, trust_ledger


def test_trust_drift_cools_only_inactive_bonds(tmp_path):
    p = tmp_path / "td.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("A", "B", "C"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, d = ids

    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=20.0, reason="old_friend")
    trust_ledger.adjust_trust(c, a, d, day=55, trust_delta=20.0, reason="active_friend")
    c.commit()

    res = trust_decay.daily_trust_drift(c, day=60)
    assert res["adjusted"] == 1
    assert c.execute("SELECT trust FROM trust_scores WHERE a_id=? AND b_id=?", (a, b)).fetchone()["trust"] == 69.5
    assert c.execute("SELECT trust FROM trust_scores WHERE a_id=? AND b_id=?", (a, d)).fetchone()["trust"] == 70.0
    c.close()

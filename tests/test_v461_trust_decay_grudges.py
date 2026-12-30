"""Tests for v4.61 stale grudge cooling in trust_decay."""
from __future__ import annotations

from miniville import db as dbmod, trust_decay, trust_ledger


def test_dormant_grudge_cools_alongside_trust_drift(tmp_path):
    p = tmp_path / "td_v461.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob", "Cara"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, f = ids

    # Dormant edge with neutral trust but lingering grudge
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=0.0, grudge_delta=6.0, reason="old_feud")
    # Fresh edge (should NOT be touched on day 50)
    trust_ledger.adjust_trust(c, a, f, day=40, trust_delta=-10.0, grudge_delta=8.0, reason="fresh_feud")
    c.commit()

    res = trust_decay.daily_trust_drift(c, day=50)
    c.commit()
    assert res["adjusted"] == 1
    assert res["grudges_cooled"] == 1

    old_row = c.execute(
        "SELECT trust, grudge, last_updated_day FROM trust_scores WHERE a_id = ? AND b_id = ?",
        (a, b),
    ).fetchone()
    assert old_row["grudge"] == 5.5
    assert old_row["trust"] == 50.0
    assert old_row["last_updated_day"] == 50

    fresh_row = c.execute(
        "SELECT trust, grudge, last_updated_day FROM trust_scores WHERE a_id = ? AND b_id = ?",
        (a, f),
    ).fetchone()
    assert fresh_row["grudge"] == 8.0
    assert fresh_row["last_updated_day"] == 40
    c.close()

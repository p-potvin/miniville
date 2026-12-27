"""Tests for Time-Healed Forgiveness (v1.43)."""
from __future__ import annotations

from miniville import db as dbmod, grudge_forgiveness, trust_ledger


def test_quiet_forgiveness_clears_only_aged_minor_grudges(tmp_path):
    p = tmp_path / "gf.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("A", "B", "C"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, d = ids

    # Aged minor grudge (should heal)
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-2.0, grudge_delta=3.0, reason="minor_snub")
    # Aged heavy grudge (must stay)
    trust_ledger.adjust_trust(c, a, d, day=1, trust_delta=-10.0, grudge_delta=15.0, reason="betrayal")
    c.commit()

    res = grudge_forgiveness.daily_quiet_forgiveness(c, day=20)
    assert res["forgiven"] == 1
    healed = c.execute("SELECT grudge, trust FROM trust_scores WHERE a_id=? AND b_id=?", (a, b)).fetchone()
    kept = c.execute("SELECT grudge FROM trust_scores WHERE a_id=? AND b_id=?", (a, d)).fetchone()
    assert healed["grudge"] == 0.0 and healed["trust"] == 49.5
    assert kept["grudge"] == 15.0
    c.close()

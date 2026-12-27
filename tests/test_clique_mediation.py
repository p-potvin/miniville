"""Tests for Broker-Led Inter-Clique Rivalry Cooling (v1.68)."""
from __future__ import annotations

from miniville import clique_mediation, coalitions, db as dbmod, trust_ledger


def test_broker_cools_cross_clique_grudge(tmp_path):
    p = tmp_path / "cm_med.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("A1", "A2", "A3", "B1", "B2", "B3", "Broker"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a1, a2, a3, b1, b2, b3, broker = ids

    for x, y in ((a1, a2), (a2, a3), (a1, a3), (b1, b2), (b2, b3), (b1, b3)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 75, 'friend')",
            (min(x, y), max(x, y)),
        )
    coalitions.recompute_coalitions(c, day=7, force=True)

    trust_ledger.adjust_trust(c, broker, a1, day=7, trust_delta=15.0, reason="friend")
    trust_ledger.adjust_trust(c, broker, b1, day=7, trust_delta=15.0, reason="friend")
    trust_ledger.adjust_trust(c, a1, b1, day=7, trust_delta=-8.0, grudge_delta=10.0, reason="clash")
    c.commit()

    res = clique_mediation.daily_broker_mediation(c, day=8)
    assert res["mediated"] is True
    row = c.execute("SELECT grudge, trust FROM trust_scores WHERE a_id=? AND b_id=?", (a1, b1)).fetchone()
    assert row["grudge"] == 7.0 and row["trust"] == 44.0
    c.close()

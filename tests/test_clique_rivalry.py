"""Tests for Inter-Clique Tension & Rivalry Index (v1.20)."""
from __future__ import annotations

from miniville import clique_rivalry, coalitions, db as dbmod, trust_ledger


def test_clique_rivalry_detects_cross_circle_grudges(tmp_path):
    p = tmp_path / "cr.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("A1", "A2", "A3", "B1", "B2", "B3"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 31, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a1, a2, a3, b1, b2, b3 = ids

    # Two distinct strong circles
    for x, y in ((a1, a2), (a2, a3), (a1, a3), (b1, b2), (b2, b3), (b1, b3)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 75, 'friend')",
            (min(x, y), max(x, y)),
        )
    coalitions.recompute_coalitions(c, day=7, force=True)

    # Cross-clique grudge
    trust_ledger.adjust_trust(c, a1, b1, day=7, trust_delta=-20, grudge_delta=18.0, reason="slander")
    trust_ledger.adjust_trust(c, b2, a2, day=7, trust_delta=-15, grudge_delta=12.0, reason="slander")
    c.commit()

    res = clique_rivalry.recompute_clique_rivalries(c, day=7, force=True)
    assert res["updated"] is True and res["rivalries"] == 1
    summ = clique_rivalry.clique_rivalry_summary(c)
    assert summ["total_rivalries"] == 1
    assert summ["rivalries"][0]["grudge_edges"] == 2
    assert summ["peak_grudge"] == 15.0

    # Cooldown applies next day
    assert clique_rivalry.recompute_clique_rivalries(c, day=8, force=False)["reason"] == "cooldown"
    c.close()

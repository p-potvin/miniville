"""Tests for Warm Inter-Clique Cooperation (v1.49)."""
from __future__ import annotations

from miniville import clique_cooperation, coalitions, db as dbmod, trust_ledger


def test_clique_cooperation_warms_friendly_bridge_links(tmp_path):
    p = tmp_path / "cc.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("A1", "A2", "A3", "B1", "B2", "B3"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a1, a2, a3, b1, b2, b3 = ids

    for x, y in ((a1, a2), (a2, a3), (a1, a3), (b1, b2), (b2, b3), (b1, b3)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 75, 'friend')",
            (min(x, y), max(x, y)),
        )
    coalitions.recompute_coalitions(c, day=7, force=True)

    trust_ledger.adjust_trust(c, a1, b1, day=7, trust_delta=20.0, reason="friend")
    trust_ledger.adjust_trust(c, a2, b2, day=7, trust_delta=18.0, reason="friend")
    c.commit()

    res = clique_cooperation.maybe_clique_cooperation(c, day=8)
    assert res["cooperated"] is True and res["bridges"] == 2
    t = c.execute("SELECT trust FROM trust_scores WHERE a_id=? AND b_id=?", (a1, b1)).fetchone()["trust"]
    assert t == 71.0
    c.close()

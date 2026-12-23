"""Tests for emergent social cliques & village coalitions (v1.05)."""
from __future__ import annotations

from miniville import coalitions, db as dbmod, trust_ledger


def test_coalitions_detects_connected_circles(tmp_path):
    p = tmp_path / "co.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob", "Carol", "Dave", "Eve"):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 31, 'F', 1, 0)",
            (nm,),
        )
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, carol, dave, eve = ids

    # Strong triangle: Alice - Bob - Carol
    for x, y in ((a, b), (b, carol), (a, carol)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 72, 'friend')",
            (min(x, y), max(x, y)),
        )
        trust_ledger.adjust_trust(c, x, y, day=7, trust_delta=20, reason="shared_club")
    # Weak pair: Dave - Eve (below threshold, should NOT form clique)
    c.execute(
        "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 20, 20, 'acquaintance')",
        (min(dave, eve), max(dave, eve)),
    )
    c.commit()

    res = coalitions.recompute_coalitions(c, day=7, force=True)
    assert res["updated"] is True and res["cliques"] == 1

    summ = coalitions.coalitions_summary(c)
    assert summ["total_cliques"] == 1
    assert summ["largest_size"] == 3
    assert summ["cliques"][0]["avg_trust"] == 70.0
    assert len(summ["cliques"][0]["members"]) == 3

    # Cooldown prevents unnecessary recompute on next day
    res2 = coalitions.recompute_coalitions(c, day=8, force=False)
    assert res2["updated"] is False and res2["reason"] == "cooldown"
    c.close()

"""Tests for grudge-driven clique exit & coalition turnover (v1.37)."""
from __future__ import annotations

from miniville import clique_defection, coalitions, db as dbmod, trust_ledger


def test_member_exits_clique_after_two_heavy_grudges(tmp_path):
    p = tmp_path / "cd.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, carol = ids

    for x, y in ((a, b), (b, carol), (a, carol)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 75, 'friend')",
            (min(x, y), max(x, y)),
        )
    coalitions.recompute_coalitions(c, day=7, force=True)

    # Alice clashes heavily with both Bob and Carol
    trust_ledger.adjust_trust(c, a, b, day=7, trust_delta=-20, grudge_delta=18, reason="slander")
    trust_ledger.adjust_trust(c, a, carol, day=7, trust_delta=-20, grudge_delta=16, reason="slander")
    c.commit()

    res = clique_defection.daily_clique_exits(c, day=8)
    assert res["exits"] == 1
    remaining = c.execute("SELECT COUNT(*) AS n FROM clique_members").fetchone()["n"]
    assert remaining == 2
    size = c.execute("SELECT size FROM social_cliques LIMIT 1").fetchone()["size"]
    assert size == 2
    c.close()

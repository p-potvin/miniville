"""Tests for Bridge-Sponsored Clique Induction (v1.52)."""
from __future__ import annotations

from miniville import clique_welcome, coalitions, db as dbmod, trust_ledger


def test_outsider_joins_clique_with_two_trusted_sponsors(tmp_path):
    p = tmp_path / "cw.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("A", "B", "C", "Outsider"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, carol, out = ids

    for x, y in ((a, b), (b, carol), (a, carol)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 75, 'friend')",
            (min(x, y), max(x, y)),
        )
    coalitions.recompute_coalitions(c, day=7, force=True)

    trust_ledger.adjust_trust(c, out, a, day=7, trust_delta=20, reason="friend")
    trust_ledger.adjust_trust(c, out, b, day=7, trust_delta=18, reason="friend")
    c.commit()

    res = clique_welcome.daily_clique_inductions(c, day=8)
    assert res["inducted"] == 1
    assert c.execute("SELECT COUNT(*) AS n FROM clique_members").fetchone()["n"] == 4
    assert c.execute("SELECT size FROM social_cliques LIMIT 1").fetchone()["size"] == 4
    c.close()

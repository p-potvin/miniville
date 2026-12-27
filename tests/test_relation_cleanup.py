"""Tests for Deceased-Resident Relational Cleanup (v1.55)."""
from __future__ import annotations

from miniville import coalitions, db as dbmod, relation_cleanup


def test_deceased_member_removed_from_clique(tmp_path):
    p = tmp_path / "rc.db"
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

    c.execute("UPDATE agents SET alive = 0 WHERE id = ?", (carol,))
    c.commit()

    res = relation_cleanup.daily_deceased_clique_cleanup(c)
    assert res["removed"] == 1
    assert c.execute("SELECT COUNT(*) AS n FROM clique_members").fetchone()["n"] == 2
    assert c.execute("SELECT size FROM social_cliques LIMIT 1").fetchone()["size"] == 2
    c.close()

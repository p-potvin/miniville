"""Tests for Per-Circle Cohesion & Morale Snapshot (v1.60)."""
from __future__ import annotations

from miniville import clique_morale, coalitions, db as dbmod, trust_ledger


def test_clique_morale_snapshot_scores_circle(tmp_path):
    p = tmp_path / "cm.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, social) VALUES (?, 70)", (aid,))
        ids.append(aid)
    a, b, carol = ids

    for x, y in ((a, b), (b, carol), (a, carol)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 75, 'friend')",
            (min(x, y), max(x, y)),
        )
    coalitions.recompute_coalitions(c, day=7, force=True)
    trust_ledger.adjust_trust(c, a, b, day=7, trust_delta=20.0, reason="friend")
    c.commit()

    res = clique_morale.clique_morale_snapshot(c, limit=5)
    assert len(res) == 1
    assert res[0]["avg_trust"] == 70.0
    assert res[0]["avg_social"] == 70.0
    assert res[0]["morale_score"] == 70.0
    c.close()

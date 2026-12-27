"""Tests for Emergent Clique Gatherings (v1.32)."""
from __future__ import annotations

from miniville import clique_events, coalitions, db as dbmod


def test_clique_gathering_warms_ring_neighbors_and_is_idempotent(tmp_path):
    p = tmp_path / "ce.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district, capacity) VALUES ('Town Green', 'park', 'Center', 30)")
    ids = []
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 29, 'F', 1, 0)", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, social, fun) VALUES (?, 50, 50)", (aid,))
        ids.append(aid)
    a, b, carol = ids

    for x, y in ((a, b), (b, carol), (a, carol)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 75, 'friend')",
            (min(x, y), max(x, y)),
        )
    coalitions.recompute_coalitions(c, day=7, force=True)
    c.commit()

    res = clique_events.daily_clique_gathering(c, day=7, seed="cg-test")
    assert res["held"] is True and res["attendees"] == 3
    social_a = c.execute("SELECT social FROM agent_state WHERE agent_id=?", (a,)).fetchone()["social"]
    assert social_a == 53
    assert c.execute("SELECT COUNT(*) AS n FROM trust_scores").fetchone()["n"] == 3

    assert clique_events.daily_clique_gathering(c, day=7, seed="cg-test")["reason"] == "already_run"
    c.close()

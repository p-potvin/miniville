"""Tests for Allied Household Neighbor Check-Ins (v1.45)."""
from __future__ import annotations

from miniville import db as dbmod, household_ties, neighbor_checkins


def test_neighbor_checkin_lifts_social_and_trust(tmp_path):
    p = tmp_path / "nc.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO households (name) VALUES ('Maple House')")
    h1 = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO households (name) VALUES ('Birch House')")
    h2 = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES ('Alice', 35, 'F', 1, 0, ?)", (h1,))
    a = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agent_state (agent_id, social) VALUES (?, 30)", (a,))

    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES ('Bob', 34, 'M', 1, 0, ?)", (h2,))
    b = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agent_state (agent_id, social) VALUES (?, 75)", (b,))

    c.execute("INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 70, 60, 'friend')", (min(a, b), max(a, b)))
    household_ties.recompute_alliances(c, day=7, force=True)
    c.commit()

    res = neighbor_checkins.daily_neighbor_checkins(c, day=8)
    assert res["checkins"] == 1
    assert c.execute("SELECT social FROM agent_state WHERE agent_id=?", (a,)).fetchone()["social"] == 34
    assert c.execute("SELECT trust FROM trust_scores WHERE a_id=? AND b_id=?", (a, b)).fetchone()["trust"] == 51.5
    c.close()

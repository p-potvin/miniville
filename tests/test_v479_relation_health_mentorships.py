"""Tests for v4.79 mentorship and clique_rivalries counts in relation_health."""
from __future__ import annotations

from miniville import clique_rivalry, db as dbmod, relation_health


def test_relation_health_includes_mentorships_and_rivalries(tmp_path):
    p = tmp_path / "rh_v479.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('M', 48, 'F', 1, 0)")
    mid = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('A1', 22, 'M', 1, 0)")
    a1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('A2', 23, 'F', 1, 0)")
    a2 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute(
        "INSERT INTO mentorships (apprentice_id, mentor_id, craft, started_tick, lessons, target_lessons, status) VALUES (?, ?, 'baking', 0, 2, 5, 'active')",
        (a1, mid),
    )
    c.execute(
        "INSERT INTO mentorships (apprentice_id, mentor_id, craft, started_tick, lessons, target_lessons, status) VALUES (?, ?, 'baking', 0, 5, 5, 'graduated')",
        (a2, mid),
    )
    clique_rivalry.ensure_clique_rivalry_schema(c)
    c.execute("INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, 'A', 2, 50, 50, '')")
    c1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, 'B', 2, 50, 50, '')")
    c2 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO clique_rivalries (day, clique_a_id, clique_b_id, grudge_edges, avg_grudge, summary) VALUES (1, ?, ?, 2, 12.0, 'Rivalry')", (c1, c2))
    c.commit()

    m = relation_health.social_health_metrics(c)
    assert m["active_mentorships"] == 1
    assert m["table_rows"]["mentorships_graduated"] == 1
    assert m["table_rows"]["clique_rivalries"] == 1
    c.close()

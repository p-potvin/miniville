"""Tests for v4.75 graduated mentorships weight in social_influence.top_social_pillars."""
from __future__ import annotations

from miniville import db as dbmod, social_influence


def test_top_social_pillars_weights_graduated_mentorships(tmp_path):
    p = tmp_path / "pillars_mentor.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, standing) VALUES ('Mentor', 48, 'F', 1, 0, 5)")
    mid = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, standing) VALUES ('App1', 22, 'M', 1, 0, 0)")
    a1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, standing) VALUES ('App2', 23, 'F', 1, 0, 0)")
    a2 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])

    c.execute(
        "INSERT INTO mentorships (apprentice_id, mentor_id, craft, started_tick, lessons, target_lessons, status) VALUES (?, ?, 'baking', 0, 5, 5, 'graduated')",
        (a1, mid),
    )
    c.execute(
        "INSERT INTO mentorships (apprentice_id, mentor_id, craft, started_tick, lessons, target_lessons, status) VALUES (?, ?, 'baking', 0, 5, 5, 'graduated')",
        (a2, mid),
    )
    c.commit()

    pillars = social_influence.top_social_pillars(c, limit=5)
    assert len(pillars) == 1
    assert pillars[0]["name"] == "Mentor"
    assert pillars[0]["mentorships_graduated"] == 2
    assert pillars[0]["social_capital"] == 4.0
    c.close()

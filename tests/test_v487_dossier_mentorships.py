"""Tests for v4.87 mentorships section in trust_profile.resident_dossier."""
from __future__ import annotations

from miniville import db as dbmod, trust_profile


def test_resident_dossier_includes_mentorships(tmp_path):
    p = tmp_path / "tp_mentor.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Mentor', 48, 'F', 1, 0)")
    mid = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('App', 22, 'M', 1, 0)")
    aid = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute(
        "INSERT INTO mentorships (apprentice_id, mentor_id, craft, started_tick, lessons, target_lessons, status) VALUES (?, ?, 'carpentry', 0, 5, 5, 'graduated')",
        (aid, mid),
    )
    c.commit()

    d_m = trust_profile.resident_dossier(c, mid, limit=5)
    assert len(d_m["mentorships"]) == 1
    assert d_m["mentorships"][0]["role"] == "mentor"
    assert d_m["mentorships"][0]["other_name"] == "App"
    assert d_m["mentorships"][0]["craft"] == "carpentry"

    d_a = trust_profile.resident_dossier(c, aid, limit=5)
    assert len(d_a["mentorships"]) == 1
    assert d_a["mentorships"][0]["role"] == "apprentice"
    assert d_a["mentorships"][0]["other_name"] == "Mentor"
    c.close()

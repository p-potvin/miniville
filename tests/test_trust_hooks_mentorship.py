"""Tests for trust_ledger hooks inside mentorship.py (v1.08)."""
from __future__ import annotations

from miniville import db as dbmod, mentorship


def test_mentorship_graduation_builds_mutual_trust(tmp_path):
    p = tmp_path / "th_m.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district, capacity) VALUES ('Old Mill Workshop', 'work', 'Downtown', 20)")
    vid = c.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    ids = []
    for nm, age in (("Mentor", 52), ("Apprentice", 24)):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, skills_json) VALUES (?, ?, 'F', 1, 0, '[\"carpentry\"]')",
            (nm, age),
        )
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, place_id, fun, stress) VALUES (?, ?, 50, 30)", (aid, vid))
        ids.append(aid)
    mid, aid = ids
    c.execute(
        "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 40, 40, 'friend')",
        (min(mid, aid), max(mid, aid)),
    )
    c.execute(
        """INSERT INTO mentorships (apprentice_id, mentor_id, craft, venue_id, started_tick, lessons, target_lessons, status)
           VALUES (?, ?, 'carpentry', ?, 0, 4, 5, 'active')""",
        (aid, mid, vid),
    )
    c.commit()

    old_p = mentorship.P_DAILY_LESSON
    mentorship.P_DAILY_LESSON = 1.0
    try:
        res = mentorship.step_mentorships(c, tick=48 * 5, seed="m-test")
    finally:
        mentorship.P_DAILY_LESSON = old_p

    assert res["lessons"] == 1 and res["graduated"] == 1
    r_am = c.execute("SELECT trust, reliability FROM trust_scores WHERE a_id=? AND b_id=?", (aid, mid)).fetchone()
    r_ma = c.execute("SELECT trust, reliability FROM trust_scores WHERE a_id=? AND b_id=?", (mid, aid)).fetchone()
    assert r_am["trust"] == 58.0 and r_am["reliability"] == 57.0
    assert r_ma["trust"] == 56.5 and r_ma["reliability"] == 58.0
    c.close()

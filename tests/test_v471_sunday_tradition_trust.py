"""Tests for v4.71 trust_ledger boost on Sunday household traditions."""
from __future__ import annotations

from miniville import db as dbmod, mentorship, timekeeper


def test_sunday_tradition_boosts_trust_ledger(tmp_path):
    p = tmp_path / "trad_v471.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district) VALUES ('Maple House', 'home', 'North')")
    home_id = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO households (name, home_place_id, tradition) VALUES ('Maple Family', ?, 'Sunday potluck dinners')", (home_id,))
    hid = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES ('Mom', 42, 'F', 1, 0, ?)", (hid,))
    a1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES ('Dad', 43, 'M', 1, 0, ?)", (hid,))
    a2 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO agent_state (agent_id, social, fun, stress) VALUES (?, 50, 50, 30)", (a1,))
    c.execute("INSERT INTO agent_state (agent_id, social, fun, stress) VALUES (?, 50, 50, 30)", (a2,))
    c.commit()

    sunday_tick = 6 * timekeeper.TICKS_PER_DAY  # day % 7 == 6
    emitted = mentorship.sunday_traditions(c, sunday_tick, seed="test")
    c.commit()
    assert emitted == 1

    for src, dst in ((a1, a2), (a2, a1)):
        row = c.execute(
            "SELECT trust, reliability, reason FROM trust_scores WHERE a_id = ? AND b_id = ?",
            (src, dst),
        ).fetchone()
        assert row is not None
        assert row["trust"] == 51.5
        assert row["reliability"] == 51.0
        assert row["reason"] == "family_tradition"
    c.close()

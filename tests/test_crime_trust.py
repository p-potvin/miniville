"""Tests for trust_ledger wiring in crime grudges (v1.80)."""
from __future__ import annotations

from miniville import crime, db as dbmod


def test_crime_grudge_hits_victim_trust(tmp_path):
    p = tmp_path / "ct_crime.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Victim', 35, 'F', 1, 0)")
    victim = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Thief', 28, 'M', 1, 0)")
    thief = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    crime._grudge(c, victim, thief)
    row = c.execute("SELECT trust, reliability, grudge FROM trust_scores WHERE a_id=? AND b_id=?", (victim, thief)).fetchone()
    assert row["trust"] == 42.0 and row["reliability"] == 44.0 and row["grudge"] == 10.0
    c.close()

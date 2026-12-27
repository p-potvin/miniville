"""Tests for trust_ledger wiring in community potlucks (v1.75)."""
from __future__ import annotations

from miniville import db as dbmod, potlucks
from miniville.timekeeper import TICKS_PER_DAY


def test_potluck_warm_pair_lifts_mutual_trust(tmp_path):
    p = tmp_path / "pt.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    a = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 31, 'M', 1, 0)")
    b = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    potlucks._warm_pair(c, a, b, tick=5 * TICKS_PER_DAY)
    c.commit()

    ab = c.execute("SELECT trust, reliability FROM trust_scores WHERE a_id=? AND b_id=?", (a, b)).fetchone()
    ba = c.execute("SELECT trust, reliability FROM trust_scores WHERE a_id=? AND b_id=?", (b, a)).fetchone()
    assert ab["trust"] == 51.5 and ab["reliability"] == 51.0
    assert ba["trust"] == 51.5 and ba["reliability"] == 51.0
    c.close()

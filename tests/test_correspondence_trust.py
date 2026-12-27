"""Tests for trust_ledger wiring in hometown correspondence (v1.76)."""
from __future__ import annotations

from miniville import correspondence, db as dbmod
from miniville.timekeeper import TICKS_PER_DAY


def test_bond_over_origins_warms_mutual_trust(tmp_path):
    p = tmp_path / "ct.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, origin_state) VALUES ('Alice', 30, 'F', 1, 0, 'VT')")
    a = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agent_state (agent_id, social, fun) VALUES (?, 50, 50)", (a,))
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, origin_state) VALUES ('Bob', 31, 'M', 1, 0, 'VT')")
    b = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agent_state (agent_id, social, fun) VALUES (?, 50, 50)", (b,))
    c.commit()

    hits = 0
    for day in range(1, 20):
        hits += correspondence.bond_over_origins(c, day * TICKS_PER_DAY, seed="vt_seed")
        if hits:
            break
    assert hits >= 1
    row = c.execute("SELECT trust FROM trust_scores WHERE a_id=? AND b_id=?", (a, b)).fetchone()
    assert row is not None and row["trust"] >= 52.0
    c.close()

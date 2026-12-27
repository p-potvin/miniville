"""Tests for Intra-Household Peace Talks (v1.56)."""
from __future__ import annotations

from miniville import db as dbmod, household_mediation, trust_ledger


def test_household_mediation_cools_family_grudge(tmp_path):
    p = tmp_path / "hm.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO households (name) VALUES ('Cedar House')")
    hh = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES ('Alice', 35, 'F', 1, 0, ?)", (hh,))
    a = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES ('Bob', 36, 'M', 1, 0, ?)", (hh,))
    b = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 30.0, 'spouse')", (min(a, b), max(a, b)))
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-10.0, grudge_delta=12.0, reason="argument")
    c.commit()

    res = household_mediation.daily_household_mediation(c, day=2)
    assert res["talks"] == 1
    row = c.execute("SELECT grudge, trust FROM trust_scores WHERE a_id=? AND b_id=?", (a, b)).fetchone()
    assert row["grudge"] == 8.0 and row["trust"] == 42.0
    aff = c.execute("SELECT affinity FROM relationships WHERE a_id=? AND b_id=?", (min(a, b), max(a, b))).fetchone()["affinity"]
    assert aff == 33.0
    c.close()

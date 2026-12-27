"""Tests for Internal Household Solidarity Index (v1.40)."""
from __future__ import annotations

from miniville import db as dbmod, household_solidarity, trust_ledger


def test_household_solidarity_ranks_warm_above_strained(tmp_path):
    p = tmp_path / "hs.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO households (name) VALUES ('Warm Home')")
    h1 = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO households (name) VALUES ('Tense Home')")
    h2 = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    ids = []
    for nm, hh in (("W1", h1), ("W2", h1), ("T1", h2), ("T2", h2)):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES (?, 30, 'F', 1, 0, ?)", (nm, hh))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    w1, w2, t1, t2 = ids

    c.execute("INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 80, 'spouse')", (min(w1, w2), max(w1, w2)))
    c.execute("INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 60, -10, 'friction')", (min(t1, t2), max(t1, t2)))
    trust_ledger.adjust_trust(c, w1, w2, day=1, trust_delta=25, reason="family")
    trust_ledger.adjust_trust(c, t1, t2, day=1, trust_delta=-20, grudge_delta=15, reason="argument")
    c.commit()

    summ = household_solidarity.solidarity_summary(c)
    assert summ["count"] == 2
    assert summ["strongest"]["household_name"] == "Warm Home"
    assert summ["most_strained"]["household_name"] == "Tense Home"
    assert summ["strongest"]["solidarity_score"] > summ["most_strained"]["solidarity_score"]
    c.close()

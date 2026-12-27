"""Tests for trust_ledger wiring in peer banking (v1.79)."""
from __future__ import annotations

from miniville import banking, db as dbmod
from miniville.timekeeper import TICKS_PER_DAY


def test_banking_bump_rel_updates_trust_and_reliability(tmp_path):
    p = tmp_path / "bt.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Lender', 40, 'F', 1, 0)")
    lender = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Borrower', 30, 'M', 1, 0)")
    borrower = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    banking._bump_rel(c, lender, borrower, 3 * TICKS_PER_DAY, fam_delta=2.0, aff_delta=4.0)
    r1 = c.execute("SELECT trust, reliability FROM trust_scores WHERE a_id=? AND b_id=?", (lender, borrower)).fetchone()
    assert r1["trust"] == 52.0 and r1["reliability"] == 52.0

    banking._bump_rel(c, lender, borrower, 4 * TICKS_PER_DAY, fam_delta=0.0, aff_delta=-5.0)
    r2 = c.execute("SELECT trust, reliability, grudge FROM trust_scores WHERE a_id=? AND b_id=?", (lender, borrower)).fetchone()
    assert r2["trust"] == 49.0 and r2["reliability"] == 48.0 and r2["grudge"] == 3.0
    c.close()

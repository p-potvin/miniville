"""Integration checks for banking & crime trust hooks and money conservation (v1.82)."""
from __future__ import annotations

from miniville import banking, crime, db as dbmod
from miniville.timekeeper import TICKS_PER_DAY


def _total_money(conn) -> int:
    a = conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS s FROM agent_state").fetchone()["s"]
    b = conn.execute("SELECT COALESCE(SUM(balance_cents), 0) AS s FROM businesses").fetchone()["s"]
    t = conn.execute("SELECT COALESCE(balance_cents, 0) AS s FROM town_account WHERE id = 1").fetchone()
    return int(a) + int(b) + (int(t["s"]) if t else 0)


def test_banking_and_crime_hooks_preserve_total_money(tmp_path):
    p = tmp_path / "mth.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, money_cents) VALUES (?, 5000)", (aid,))
    c.commit()

    before = _total_money(c)
    banking._bump_rel(c, 1, 2, 2 * TICKS_PER_DAY, fam_delta=1.0, aff_delta=3.0)
    crime._grudge(c, 2, 3)
    c.commit()

    assert _total_money(c) == before
    assert c.execute("SELECT COUNT(*) AS n FROM trust_scores").fetchone()["n"] >= 3
    c.close()

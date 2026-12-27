"""Tests for conserved cross-household alliance gifts (v1.36)."""
from __future__ import annotations

from miniville import db as dbmod, household_gifts, household_ties


def test_household_alliance_gift_conserves_money(tmp_path):
    p = tmp_path / "hg.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO households (name) VALUES ('Oak House')")
    h1 = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO households (name) VALUES ('Pine House')")
    h2 = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES ('Alice', 35, 'F', 1, 0, ?)", (h1,))
    a = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agent_state (agent_id, money_cents) VALUES (?, 20000)", (a,))

    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES ('Bob', 34, 'M', 1, 0, ?)", (h2,))
    b = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agent_state (agent_id, money_cents) VALUES (?, 5000)", (b,))

    c.execute(
        "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 70, 60, 'friend')",
        (min(a, b), max(a, b)),
    )
    household_ties.recompute_alliances(c, day=7, force=True)
    c.commit()

    before = c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"]
    res = household_gifts.maybe_exchange_alliance_gifts(c, day=7, force=True)
    after = c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"]

    assert res["held"] is True and res["gifts"] == 1 and res["total_cents"] == 500
    assert after == before
    assert c.execute("SELECT trust FROM trust_scores WHERE a_id=? AND b_id=?", (b, a)).fetchone()["trust"] == 52.5
    assert household_gifts.maybe_exchange_alliance_gifts(c, day=8, force=False)["reason"] == "cooldown"
    c.close()

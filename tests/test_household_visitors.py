"""Tests for Active Cross-Household Alliance Summary (v1.65)."""
from __future__ import annotations

from miniville import db as dbmod, household_gifts, household_ties, household_visitors


def test_list_active_alliances_includes_gift_counts(tmp_path):
    p = tmp_path / "hv.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO households (name) VALUES ('Oak House')")
    h1 = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO households (name) VALUES ('Elm House')")
    h2 = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES ('Alice', 35, 'F', 1, 0, ?)", (h1,))
    a = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agent_state (agent_id, money_cents) VALUES (?, 20000)", (a,))
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES ('Bob', 34, 'M', 1, 0, ?)", (h2,))
    b = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agent_state (agent_id, money_cents) VALUES (?, 5000)", (b,))
    c.execute("INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 70, 60, 'friend')", (min(a, b), max(a, b)))
    household_ties.recompute_alliances(c, day=7, force=True)
    household_gifts.maybe_exchange_alliance_gifts(c, day=7, force=True)
    c.commit()

    active = household_visitors.list_active_alliances(c, limit=5)
    assert len(active) == 1
    assert active[0]["hh_a_name"] == "Oak House"
    assert active[0]["hh_b_name"] == "Elm House"
    assert active[0]["gifts_exchanged"] == 1
    c.close()

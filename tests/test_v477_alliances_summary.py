"""Tests for v4.77 alliances_summary in household_visitors."""
from __future__ import annotations

from miniville import db as dbmod, household_visitors


def test_alliances_summary_aggregates_counts_and_gifts(tmp_path):
    p = tmp_path / "hv_v477.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district) VALUES ('H1', 'home', 'North')")
    p1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO places (name, kind, district) VALUES ('H2', 'home', 'South')")
    p2 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO households (name, home_place_id) VALUES ('Oak', ?)", (p1,))
    h1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO households (name, home_place_id) VALUES ('Pine', ?)", (p2,))
    h2 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES ('A', 30, 'F', 1, 0, ?)", (h1,))
    a1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES ('B', 31, 'M', 1, 0, ?)", (h2,))
    b1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute(
        "CREATE TABLE IF NOT EXISTS household_alliances (day INTEGER, hh_a_id INTEGER, hh_b_id INTEGER, bridge_links INTEGER, avg_affinity REAL)"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS household_gifts (id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER, giver_id INTEGER, receiver_id INTEGER, amount_cents INTEGER)"
    )
    c.execute("INSERT INTO household_alliances (day, hh_a_id, hh_b_id, bridge_links, avg_affinity) VALUES (1, ?, ?, 3, 72.5)", (h1, h2))
    c.execute("INSERT INTO household_gifts (day, giver_id, receiver_id, amount_cents) VALUES (1, ?, ?, 250)", (a1, b1))
    c.commit()

    summ = household_visitors.alliances_summary(c, limit=10)
    assert summ["count"] == 1
    assert summ["total_gifts_exchanged"] == 1
    assert summ["total_gift_cents"] == 250
    assert summ["top_alliance"]["hh_a_name"] == "Oak"
    assert summ["top_alliance"]["hh_b_name"] == "Pine"
    c.close()

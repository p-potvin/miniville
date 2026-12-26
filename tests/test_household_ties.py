"""Tests for household cohesion & cross-household alliances (v1.13)."""
from __future__ import annotations

from miniville import db as dbmod, household_ties


def test_cross_household_alliances(tmp_path):
    p = tmp_path / "hh.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO households (name) VALUES ('Mercer House')")
    h1 = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO households (name) VALUES ('Vega House')")
    h2 = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    ids = []
    for nm, hid in (("Alice", h1), ("Bob", h1), ("Carol", h2), ("Dave", h2)):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, household_id) VALUES (?, 32, 'F', 1, 0, ?)",
            (nm, hid),
        )
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, carol, dave = ids

    for x, y, aff in ((a, carol, 60.0), (b, dave, 50.0)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 55, ?, 'friend')",
            (min(x, y), max(x, y), aff),
        )
    c.commit()

    res = household_ties.recompute_alliances(c, day=7, force=True)
    assert res["updated"] is True and res["alliances"] == 1
    summ = household_ties.household_cohesion_summary(c)
    assert summ["strongest_links"] == 2
    assert summ["alliances"][0]["avg_affinity"] == 55.0

    # Cooldown applies next day
    assert household_ties.recompute_alliances(c, day=8, force=False)["reason"] == "cooldown"
    c.close()

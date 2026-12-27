"""Tests for trust_ledger wiring in town courts (v1.77)."""
from __future__ import annotations

from miniville import courts, db as dbmod


def test_courts_verdict_updates_trust_scores(tmp_path):
    p = tmp_path / "crt.db"
    c = dbmod.connect(p)
    for idx, nm in enumerate(("Alice", "Bob", "Judge", "J1", "J2", "J3")):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, ?, 'F', 1, 0)", (nm, 30 + idx))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, money_cents, stress) VALUES (?, 5000, 20)", (aid,))
    c.execute("INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (1, 2, 50, -40, 'rival')")
    c.commit()

    heard = None
    for day in range(1, 30):
        res = courts.daily_courts(c, day=day, seed="court_trust")
        if res and res.get("plaintiff_id") is not None:
            heard = res
            break
    assert heard is not None
    rows = c.execute("SELECT COUNT(*) AS n FROM trust_scores").fetchone()["n"]
    assert rows >= 1
    c.close()

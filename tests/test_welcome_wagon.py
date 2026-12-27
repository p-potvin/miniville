"""Tests for Newcomer Welcoming & Early Social Integration (v1.39)."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, welcome_wagon


def test_welcome_wagon_connects_isolated_adult(tmp_path):
    p = tmp_path / "ww.db"
    c = dbmod.connect(p)
    ids = []
    for nm, standing in (("Host", 40), ("Vet", 20), ("Newcomer", 0)):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, standing) VALUES (?, 30, 'F', 1, 0, ?)",
            (nm, standing),
        )
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    host, vet, newcomer = ids
    trust_ledger.adjust_trust(c, vet, host, day=1, trust_delta=15.0, reason="friend")
    c.commit()

    res = welcome_wagon.daily_welcome_wagon(c, day=2)
    assert res["welcomed"] == 1
    row = c.execute(
        "SELECT trust FROM trust_scores WHERE a_id=? AND b_id=?", (newcomer, host)
    ).fetchone()
    assert row is not None and row["trust"] == 58.0

    # No longer isolated on next call
    assert welcome_wagon.daily_welcome_wagon(c, day=3)["reason"] == "none_isolated"
    c.close()

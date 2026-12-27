"""Tests for bounded trust_leaderboard (v2.11)."""
from __future__ import annotations

from miniville import db as dbmod, trust_leaderboard, trust_ledger


def test_trust_leaderboard_ranks_and_filters_deceased(tmp_path):
    p = tmp_path / "tlb.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Carol', 40, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Ghost', 80, 'M', 0, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=2, trust_delta=20.0, reliability_delta=10.0, reason="favor")
    trust_ledger.adjust_trust(c, 1, 3, day=2, trust_delta=-15.0, grudge_delta=12.0, reason="crime_victim")
    trust_ledger.adjust_trust(c, 1, 4, day=2, trust_delta=40.0, reason="legacy")
    c.commit()

    lb = trust_leaderboard.trust_leaderboard(c, limit=5)
    assert lb["most_trusted"][0]["name"] == "Bob"
    assert lb["most_distrusted"][0]["name"] == "Carol"
    names = {r["name"] for r in lb["most_trusted"] + lb["most_distrusted"]}
    assert "Ghost" not in names
    c.close()

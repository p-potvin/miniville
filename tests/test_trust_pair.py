"""Tests for O(1) trust_pair lookup helper (v2.27)."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_pair


def test_inspect_pair_returns_both_directions_and_asymmetry(tmp_path):
    p = tmp_path / "tp.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    c.execute(
        """INSERT INTO relationships(a_id,b_id,familiarity,affinity,romance,label,interactions,last_met_tick)
           VALUES(1,2,42.0,55.0,0.0,'friend',7,120)"""
    )
    trust_ledger.adjust_trust(c, 1, 2, day=5, trust_delta=20.0, reliability_delta=10.0, reason="favor")
    trust_ledger.adjust_trust(c, 2, 1, day=5, trust_delta=4.0, reason="chat")
    c.commit()

    res = trust_pair.inspect_pair(c, 1, 2)
    assert res["a_name"] == "Alice"
    assert res["b_name"] == "Bob"
    assert res["a_to_b"]["trust"] == 70.0
    assert res["b_to_a"]["trust"] == 54.0
    assert res["mutual_trust"] == 62.0
    assert res["asymmetry"] == 16.0
    assert res["relationship"]["label"] == "friend"
    assert res["relationship"]["interactions"] == 7
    c.close()

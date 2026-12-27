"""Tests for bounded trust_dyads self-join helper (v2.15)."""
from __future__ import annotations

from miniville import db as dbmod, trust_dyads, trust_ledger


def test_top_mutual_dyads_finds_bonds_and_rivalries(tmp_path):
    p = tmp_path / "tdy.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol", "Dave"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    # Mutual bond: Alice <-> Bob
    trust_ledger.adjust_trust(c, 1, 2, day=2, trust_delta=18.0, reliability_delta=12.0, reason="guild_masterpiece")
    trust_ledger.adjust_trust(c, 2, 1, day=2, trust_delta=16.0, reliability_delta=10.0, reason="guild_masterpiece")
    # Mutual rivalry: Carol <-> Dave
    trust_ledger.adjust_trust(c, 3, 4, day=3, trust_delta=-10.0, grudge_delta=14.0, reason="election_rivalry")
    trust_ledger.adjust_trust(c, 4, 3, day=3, trust_delta=-12.0, grudge_delta=10.0, reason="election_rivalry")
    c.commit()

    res = trust_dyads.top_mutual_dyads(c, limit=5)
    assert res["strongest_bonds"][0]["a_name"] == "Alice"
    assert res["strongest_bonds"][0]["b_name"] == "Bob"
    assert res["strongest_bonds"][0]["mutual_trust"] == 67.0
    assert res["hottest_rivalries"][0]["a_name"] == "Carol"
    assert res["hottest_rivalries"][0]["b_name"] == "Dave"
    assert res["hottest_rivalries"][0]["mutual_grudge"] == 12.0
    c.close()

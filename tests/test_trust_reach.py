"""Tests for bounded trust_reach social-reach helper (v2.43)."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_reach


def test_social_reach_ranks_connectors_by_ally_count(tmp_path):
    p = tmp_path / "trch.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol", "Dave"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    # Alice trusts Bob & Carol (>=60), holds grudge on Dave
    trust_ledger.adjust_trust(c, 1, 2, day=2, trust_delta=15.0, reason="favor")
    trust_ledger.adjust_trust(c, 1, 3, day=2, trust_delta=20.0, reason="favor")
    trust_ledger.adjust_trust(c, 1, 4, day=2, trust_delta=-10.0, grudge_delta=12.0, reason="feud")
    # Bob trusts Carol only
    trust_ledger.adjust_trust(c, 2, 3, day=2, trust_delta=12.0, reason="favor")
    c.commit()

    rows = trust_reach.social_reach(c, limit=5, min_trust=60.0)
    assert rows[0]["name"] == "Alice"
    assert rows[0]["ally_count"] == 2
    assert rows[0]["rival_count"] == 1
    assert rows[1]["name"] == "Bob"
    assert rows[1]["ally_count"] == 1
    c.close()

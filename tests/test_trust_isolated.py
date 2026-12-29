"""Tests for bounded trust_isolated helper (v2.83)."""
from __future__ import annotations

from miniville import db as dbmod, trust_isolated, trust_ledger


def test_isolated_residents_includes_zero_edge_agents_first(tmp_path):
    p = tmp_path / "tiso.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    # Bob trusts Alice (65), Carol has zero incoming rows
    trust_ledger.adjust_trust(c, 2, 1, day=2, trust_delta=15.0, reason="ally")
    c.commit()

    rows = trust_isolated.isolated_residents(c, limit=5, min_trust=55.0)
    assert rows[0]["name"] == "Bob" or rows[0]["name"] == "Carol"
    assert rows[0]["ally_count"] == 0
    assert rows[-1]["name"] == "Alice"
    assert rows[-1]["ally_count"] == 1
    c.close()

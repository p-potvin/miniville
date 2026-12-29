"""Tests for bounded trust_fragile detector (v2.79)."""
from __future__ import annotations

from miniville import db as dbmod, trust_fragile, trust_ledger


def test_fragile_ties_flags_high_trust_low_reliability_pairs(tmp_path):
    p = tmp_path / "tfrag.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    # Fragile: Alice trusts Bob (75) but finds him unreliable (30) -> gap 45
    trust_ledger.adjust_trust(c, 1, 2, day=2, trust_delta=25.0, reliability_delta=-20.0, reason="broken_promise")
    # Solid: Alice trusts Carol (75) and relies on her (70) -> excluded
    trust_ledger.adjust_trust(c, 1, 3, day=2, trust_delta=25.0, reliability_delta=20.0, reason="dependable")
    c.commit()

    rows = trust_fragile.fragile_ties(c, limit=5, min_trust=60.0, max_reliability=45.0)
    assert len(rows) == 1
    assert rows[0]["a_name"] == "Alice"
    assert rows[0]["b_name"] == "Bob"
    assert rows[0]["fragility_gap"] == 45.0
    c.close()

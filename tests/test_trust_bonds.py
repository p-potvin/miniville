"""Tests for bounded trust_bonds reciprocal ally helper (v2.75)."""
from __future__ import annotations

from miniville import db as dbmod, trust_bonds, trust_ledger


def test_mutual_bonds_requires_both_directions_and_low_grudge(tmp_path):
    p = tmp_path / "tbond.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    # Mutual high-trust bond: Alice <-> Bob
    trust_ledger.adjust_trust(c, 1, 2, day=2, trust_delta=25.0, reliability_delta=10.0, reason="ally")
    trust_ledger.adjust_trust(c, 2, 1, day=2, trust_delta=20.0, reliability_delta=10.0, reason="ally")
    # High trust with grudge -> excluded
    trust_ledger.adjust_trust(c, 1, 3, day=2, trust_delta=20.0, grudge_delta=8.0, reason="mixed")
    trust_ledger.adjust_trust(c, 3, 1, day=2, trust_delta=20.0, reason="ally")
    c.commit()

    rows = trust_bonds.mutual_bonds(c, limit=5, min_trust=65.0, max_grudge=5.0)
    assert len(rows) == 1
    assert rows[0]["a_name"] == "Alice"
    assert rows[0]["b_name"] == "Bob"
    assert rows[0]["avg_trust"] == 72.5
    c.close()

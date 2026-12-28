"""Tests for bounded trust_asymmetry query helper (v2.39)."""
from __future__ import annotations

from miniville import db as dbmod, trust_asymmetry, trust_ledger


def test_asymmetric_pairs_detects_lopsided_trust_and_respects_gap(tmp_path):
    p = tmp_path / "tasym.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol", "Dave"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    # Lopsided: Alice trusts Bob (80), Bob distrusts Alice (35) -> gap 45
    trust_ledger.adjust_trust(c, 1, 2, day=3, trust_delta=30.0, reason="blind_loyalty")
    trust_ledger.adjust_trust(c, 2, 1, day=3, trust_delta=-15.0, reason="suspicion")
    # Balanced: Carol <-> Dave (gap 2)
    trust_ledger.adjust_trust(c, 3, 4, day=3, trust_delta=4.0, reason="chat")
    trust_ledger.adjust_trust(c, 4, 3, day=3, trust_delta=2.0, reason="chat")
    c.commit()

    rows = trust_asymmetry.asymmetric_pairs(c, limit=10, min_gap=15.0)
    assert len(rows) == 1
    assert rows[0]["gap"] == 45.0
    assert rows[0]["more_trusting"] == "Alice"
    c.close()

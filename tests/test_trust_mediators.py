"""Tests for bounded trust_mediators helper (v2.55)."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_mediators


def test_find_mediators_returns_mutual_trusted_bridges(tmp_path):
    p = tmp_path / "tmed.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol", "Dave"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    # Carol (3) is trusted by both Alice (1) and Bob (2) -> valid mediator
    trust_ledger.adjust_trust(c, 1, 3, day=2, trust_delta=20.0, reason="ally")
    trust_ledger.adjust_trust(c, 2, 3, day=2, trust_delta=30.0, reason="ally")
    # Dave (4) is trusted only by Alice
    trust_ledger.adjust_trust(c, 1, 4, day=2, trust_delta=25.0, reason="ally")
    trust_ledger.adjust_trust(c, 2, 4, day=2, trust_delta=-10.0, reason="rival")
    c.commit()

    rows = trust_mediators.find_mediators(c, 1, 2, limit=5, min_trust=60.0)
    assert len(rows) == 1
    assert rows[0]["name"] == "Carol"
    assert rows[0]["bridge_score"] == 75.0
    c.close()

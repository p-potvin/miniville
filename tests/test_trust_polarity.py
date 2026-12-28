"""Tests for bounded trust_polarity ranking helper (v2.51)."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_polarity


def test_polarizing_residents_ranks_by_spread_and_enforces_min_raters(tmp_path):
    p = tmp_path / "tpol.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol", "Dave"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    # Dave is polarizing: Alice loves him (85), Bob distrusts him (25) -> spread 60
    trust_ledger.adjust_trust(c, 1, 4, day=2, trust_delta=35.0, reason="ally")
    trust_ledger.adjust_trust(c, 2, 4, day=2, trust_delta=-25.0, reason="rival")
    # Carol is consensus: Alice (55), Bob (52) -> spread 3
    trust_ledger.adjust_trust(c, 1, 3, day=2, trust_delta=5.0, reason="chat")
    trust_ledger.adjust_trust(c, 2, 3, day=2, trust_delta=2.0, reason="chat")
    # Alice has only 1 rater -> excluded when min_raters=2
    trust_ledger.adjust_trust(c, 3, 1, day=2, trust_delta=40.0, reason="fan")
    c.commit()

    rows = trust_polarity.polarizing_residents(c, limit=5, min_raters=2)
    assert [r["name"] for r in rows] == ["Dave", "Carol"]
    assert rows[0]["spread"] == 60.0
    c.close()

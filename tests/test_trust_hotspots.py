"""Tests for bounded trust_hotspots feud detector (v2.71)."""
from __future__ import annotations

from miniville import db as dbmod, trust_hotspots, trust_ledger


def test_feud_hotspots_prioritizes_mutual_feuds(tmp_path):
    p = tmp_path / "thot.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    # Mutual feud: Alice <-> Bob
    trust_ledger.adjust_trust(c, 1, 2, day=2, trust_delta=-15.0, grudge_delta=20.0, reason="feud")
    trust_ledger.adjust_trust(c, 2, 1, day=2, trust_delta=-10.0, grudge_delta=18.0, reason="retaliation")
    # One-sided grudge: Carol -> Alice
    trust_ledger.adjust_trust(c, 3, 1, day=2, trust_delta=-5.0, grudge_delta=12.0, reason="snub")
    c.commit()

    rows = trust_hotspots.feud_hotspots(c, limit=5, min_grudge=10.0)
    assert rows[0]["a_name"] == "Alice"
    assert rows[0]["b_name"] == "Bob"
    assert rows[0]["mutual_feud"] is True
    assert rows[0]["heat_score"] == 38.0
    assert rows[-1]["a_name"] == "Carol"
    assert rows[-1]["mutual_feud"] is False
    c.close()

"""Tests for bounded grudge_watch hotspot helper (v2.23)."""
from __future__ import annotations

from miniville import db as dbmod, grudge_watch, trust_ledger


def test_active_grudges_flags_mutual_feud_and_applies_threshold(tmp_path):
    p = tmp_path / "gw.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol", "Dave"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    # Mutual feud: Alice <-> Bob
    trust_ledger.adjust_trust(c, 1, 2, day=5, trust_delta=-12.0, grudge_delta=15.0, reason="election_rivalry")
    trust_ledger.adjust_trust(c, 2, 1, day=5, trust_delta=-10.0, grudge_delta=12.0, reason="election_rivalry")
    # One-sided grudge: Carol -> Dave
    trust_ledger.adjust_trust(c, 3, 4, day=6, trust_delta=-8.0, grudge_delta=11.0, reason="promotion_rivalry")
    # Below threshold
    trust_ledger.adjust_trust(c, 4, 3, day=6, trust_delta=-1.0, grudge_delta=2.0, reason="minor_spite")
    c.commit()

    rows = grudge_watch.active_grudges(c, limit=10, min_grudge=10.0)
    assert len(rows) == 3
    assert rows[0]["a_name"] == "Alice"
    assert rows[0]["mutual_feud"] is True
    carol = [r for r in rows if r["a_name"] == "Carol"][0]
    assert carol["mutual_feud"] is False
    c.close()

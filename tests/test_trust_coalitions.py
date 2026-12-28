"""Tests for bounded trust_coalitions shared-rival helper (v2.59)."""
from __future__ import annotations

from miniville import db as dbmod, trust_coalitions, trust_ledger


def test_shared_rival_coalitions_detects_common_enemy(tmp_path):
    p = tmp_path / "tcoal.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol", "Dave"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    # Both Alice and Bob hold grudges against Carol
    trust_ledger.adjust_trust(c, 1, 3, day=2, grudge_delta=18.0, reason="feud")
    trust_ledger.adjust_trust(c, 2, 3, day=2, grudge_delta=14.0, reason="feud")
    # Dave has a mild grudge (<10) against Carol -> ignored
    trust_ledger.adjust_trust(c, 4, 3, day=2, grudge_delta=4.0, reason="snub")
    c.commit()

    rows = trust_coalitions.shared_rival_coalitions(c, limit=5, min_grudge=10.0)
    assert len(rows) == 1
    assert rows[0]["a_name"] == "Alice"
    assert rows[0]["b_name"] == "Bob"
    assert rows[0]["target_name"] == "Carol"
    assert rows[0]["combined_grudge"] == 32.0
    c.close()

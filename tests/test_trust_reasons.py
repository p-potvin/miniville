"""Tests for bounded trust_reasons breakdown (v2.07)."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_reasons


def test_top_trust_reasons_groups_and_limits(tmp_path):
    p = tmp_path / "tr.db"
    c = dbmod.connect(p)
    for nm in ("A", "B", "C", "D"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 2, day=2, trust_delta=4.0, reason="potluck_host")
    trust_ledger.adjust_trust(c, 2, 1, day=2, trust_delta=4.0, reason="potluck_host")
    trust_ledger.adjust_trust(c, 3, 4, day=3, trust_delta=-5.0, grudge_delta=6.0, reason="crime_victim")
    c.commit()

    rows = trust_reasons.top_trust_reasons(c, limit=10)
    assert len(rows) == 2
    assert rows[0]["reason"] == "potluck_host"
    assert rows[0]["pair_count"] == 2
    assert rows[1]["reason"] == "crime_victim"
    assert rows[1]["avg_grudge"] == 6.0

    limited = trust_reasons.top_trust_reasons(c, limit=1)
    assert len(limited) == 1
    c.close()

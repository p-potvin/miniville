"""Tests for v4.93 asymmetry_summary in trust_asymmetry."""
from __future__ import annotations

from miniville import db as dbmod, trust_asymmetry, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_asymmetry_summary_counts_severe_gaps(tmp_path):
    p = tmp_path / "ta_v493.db"
    c = dbmod.connect(p)
    a, b, d = _add_adult(c, "A"), _add_adult(c, "B"), _add_adult(c, "D")
    # Severe gap (40): A->B 80, B->A 40
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=30.0, reason="loyal")
    trust_ledger.adjust_trust(c, b, a, day=1, trust_delta=-10.0, reason="wary")
    # Moderate gap (20): A->D 65, D->A 45
    trust_ledger.adjust_trust(c, a, d, day=1, trust_delta=15.0, reason="friendly")
    trust_ledger.adjust_trust(c, d, a, day=1, trust_delta=-5.0, reason="cool")
    c.commit()

    summ = trust_asymmetry.asymmetry_summary(c, limit=10)
    assert summ["total"] == 2
    assert summ["severe_count"] == 1
    assert summ["widest_gap"]["gap"] == 40.0
    assert summ["widest_gap"]["more_trusting"] == "A"
    c.close()

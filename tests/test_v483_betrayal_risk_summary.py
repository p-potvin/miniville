"""Tests for v4.83 betrayal_risk_summary in trust_reciprocity."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_reciprocity


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_betrayal_risk_summary_flags_secret_grudges(tmp_path):
    p = tmp_path / "tr_v483.db"
    c = dbmod.connect(p)
    a, b = _add_adult(c, "Alice"), _add_adult(c, "Bob")
    # Alice trusts Bob strongly (80), Bob distrusts Alice (40) with secret grudge (12)
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=30.0, reason="loyal")
    trust_ledger.adjust_trust(c, b, a, day=1, trust_delta=-10.0, grudge_delta=12.0, reason="resent")
    c.commit()

    summ = trust_reciprocity.betrayal_risk_summary(c, limit=10)
    assert summ["total"] == 1
    assert summ["secret_grudge_count"] == 1
    assert summ["top_risk"]["truster_name"] == "Alice"
    assert summ["top_risk"]["target_name"] == "Bob"
    c.close()

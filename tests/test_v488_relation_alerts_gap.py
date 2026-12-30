"""Tests for v4.88 betrayal_risk and Trust Gap headline in relation_alerts."""
from __future__ import annotations

from miniville import db as dbmod, relation_alerts, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_relation_alerts_includes_betrayal_risk(tmp_path):
    p = tmp_path / "ra_gap.db"
    c = dbmod.connect(p)
    a, b = _add_adult(c, "Alice"), _add_adult(c, "Bob")
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=30.0, reason="loyal")
    trust_ledger.adjust_trust(c, b, a, day=1, trust_delta=-10.0, grudge_delta=12.0, reason="resent")
    c.commit()

    res = relation_alerts.relation_storylines(c)
    assert res["betrayal_risk"] is not None
    assert res["betrayal_risk"]["secret_grudge_count"] == 1
    assert any(h.startswith("Trust Gap: Alice trusts Bob ") for h in res["headlines"])
    c.close()

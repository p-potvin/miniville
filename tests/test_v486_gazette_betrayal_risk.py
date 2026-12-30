"""Tests for v4.86 betrayal_risk and Trust Gap headline in gazette_brief."""
from __future__ import annotations

from miniville import db as dbmod, gazette_brief, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_gazette_brief_includes_betrayal_risk(tmp_path):
    p = tmp_path / "gb_br.db"
    c = dbmod.connect(p)
    a, b = _add_adult(c, "Alice"), _add_adult(c, "Bob")
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=30.0, reason="loyal")
    trust_ledger.adjust_trust(c, b, a, day=1, trust_delta=-10.0, grudge_delta=12.0, reason="resent")
    c.commit()

    brief = gazette_brief.build_civic_brief(c)
    assert brief["betrayal_risk"] is not None
    assert brief["betrayal_risk"]["secret_grudge_count"] == 1
    assert any(h.startswith("Trust Gap: Alice trusts Bob ") for h in brief["headlines"])
    c.close()

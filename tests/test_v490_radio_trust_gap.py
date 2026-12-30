"""Tests for v4.90 Trust Gap bulletin on WMNV 94.3 FM radio."""
from __future__ import annotations

from miniville import db as dbmod, radio, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_radio_bulletins_include_trust_gap(tmp_path):
    p = tmp_path / "radio_gap.db"
    c = dbmod.connect(p)
    a, b = _add_adult(c, "Alice"), _add_adult(c, "Bob")
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=30.0, reason="loyal")
    trust_ledger.adjust_trust(c, b, a, day=1, trust_delta=-10.0, grudge_delta=12.0, reason="resent")
    c.commit()

    res = radio.build_radio_civic_bulletin(c)
    assert any(b.startswith("Trust Gap: Alice trusts Bob ") for b in res["bulletins"])
    c.close()

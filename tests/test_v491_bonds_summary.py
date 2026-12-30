"""Tests for v4.91 bonds_summary in trust_bonds."""
from __future__ import annotations

from miniville import db as dbmod, trust_bonds, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_bonds_summary_computes_strongest_and_average(tmp_path):
    p = tmp_path / "tb_v491.db"
    c = dbmod.connect(p)
    a, b, d = _add_adult(c, "A"), _add_adult(c, "B"), _add_adult(c, "D")
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=30.0, reliability_delta=20.0, reason="ally")
    trust_ledger.adjust_trust(c, b, a, day=1, trust_delta=30.0, reliability_delta=20.0, reason="ally")
    trust_ledger.adjust_trust(c, a, d, day=1, trust_delta=18.0, reason="friend")
    trust_ledger.adjust_trust(c, d, a, day=1, trust_delta=18.0, reason="friend")
    c.commit()

    summ = trust_bonds.bonds_summary(c, limit=10)
    assert summ["total"] == 2
    assert summ["strongest_bond"]["a_name"] == "A"
    assert summ["strongest_bond"]["b_name"] == "B"
    assert summ["avg_bond_strength"] > 0.0
    c.close()

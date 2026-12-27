"""Tests for trust_ledger wiring in individual deeds (v2.03)."""
from __future__ import annotations

from miniville import db as dbmod, individual


def test_individual_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(individual, "trust_ledger")
    p = tmp_path / "ind_t.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

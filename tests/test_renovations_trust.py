"""Tests for trust_ledger wiring in home renovations (v2.00)."""
from __future__ import annotations

from miniville import db as dbmod, renovations


def test_renovations_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(renovations, "trust_ledger")
    p = tmp_path / "ren_t.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

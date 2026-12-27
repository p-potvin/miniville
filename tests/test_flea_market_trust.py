"""Tests for trust_ledger wiring in flea market trades (v1.84)."""
from __future__ import annotations

from miniville import db as dbmod, flea_market


def test_flea_market_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(flea_market, "trust_ledger")
    p = tmp_path / "fmt.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

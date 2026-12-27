"""Tests for trust_ledger wiring in clinic care visits (v1.88)."""
from __future__ import annotations

from miniville import db as dbmod, health


def test_health_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(health, "trust_ledger")
    p = tmp_path / "ht.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

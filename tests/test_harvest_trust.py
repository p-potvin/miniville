"""Tests for trust_ledger wiring in harvest sharing (v1.96)."""
from __future__ import annotations

from miniville import db as dbmod, harvest


def test_harvest_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(harvest, "trust_ledger")
    p = tmp_path / "harv_t.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

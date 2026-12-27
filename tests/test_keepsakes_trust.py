"""Tests for trust_ledger wiring in keepsake gifting (v1.89)."""
from __future__ import annotations

from miniville import db as dbmod, keepsakes


def test_keepsakes_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(keepsakes, "trust_ledger")
    p = tmp_path / "kt.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

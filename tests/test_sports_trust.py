"""Tests for trust_ledger wiring in community sports (v1.91)."""
from __future__ import annotations

from miniville import db as dbmod, sports


def test_sports_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(sports, "trust_ledger")
    p = tmp_path / "spt.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

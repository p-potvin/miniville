"""Tests for trust_ledger wiring in youth schooling (v2.01)."""
from __future__ import annotations

from miniville import db as dbmod, youth


def test_youth_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(youth, "trust_ledger")
    p = tmp_path / "yth_t.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

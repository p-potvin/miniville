"""Tests for trust_ledger wiring in neighborhood interactions (v1.87)."""
from __future__ import annotations

from miniville import db as dbmod, neighborhood


def test_neighborhood_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(neighborhood, "trust_ledger")
    p = tmp_path / "nt.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

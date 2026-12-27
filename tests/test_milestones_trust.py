"""Tests for trust_ledger wiring in family milestones (v2.05)."""
from __future__ import annotations

from miniville import db as dbmod, milestones


def test_milestones_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(milestones, "trust_ledger")
    p = tmp_path / "ms_t.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

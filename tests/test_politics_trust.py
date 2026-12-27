"""Tests for trust_ledger wiring in town politics (v1.99)."""
from __future__ import annotations

from miniville import db as dbmod, politics


def test_politics_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(politics, "trust_ledger")
    p = tmp_path / "pol_t.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

"""Tests for trust_ledger wiring in community theater (v1.92)."""
from __future__ import annotations

from miniville import db as dbmod, theater


def test_theater_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(theater, "trust_ledger")
    p = tmp_path / "tht.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

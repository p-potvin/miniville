"""Tests for trust_ledger wiring in community radio (v1.97)."""
from __future__ import annotations

from miniville import db as dbmod, radio


def test_radio_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(radio, "trust_ledger")
    p = tmp_path / "rad_t.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

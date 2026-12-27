"""Tests for trust_ledger wiring in commons library loans (v1.85)."""
from __future__ import annotations

from miniville import commons_library, db as dbmod


def test_commons_library_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(commons_library, "trust_ledger")
    p = tmp_path / "clt.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

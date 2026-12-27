"""Tests for trust_ledger wiring in town culture (v1.95)."""
from __future__ import annotations

from miniville import culture, db as dbmod


def test_culture_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(culture, "trust_ledger")
    p = tmp_path / "cult_t.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

"""Tests for trust_ledger wiring in neighborhood pets (v1.93)."""
from __future__ import annotations

from miniville import db as dbmod, pets


def test_pets_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(pets, "trust_ledger")
    p = tmp_path / "pet_t.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

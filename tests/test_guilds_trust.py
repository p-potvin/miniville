"""Tests for trust_ledger wiring in guilds (v1.83)."""
from __future__ import annotations

from miniville import db as dbmod, guilds


def test_guilds_import_and_schema_have_trust_hook(tmp_path):
    assert hasattr(guilds, "trust_ledger")
    p = tmp_path / "gt.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()

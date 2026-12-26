"""Tests for compact relational JSON snapshot export (v1.28)."""
from __future__ import annotations

import json

from miniville import db as dbmod, relation_export, trust_history


def test_relation_snapshot_export_writes_valid_json(tmp_path):
    p = tmp_path / "exp.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    trust_history.record_daily_snapshot(c, day=1)
    c.commit()

    out = tmp_path / "snap.json"
    written = relation_export.write_relation_snapshot(c, out, limit=5)
    assert written.exists()
    loaded = json.loads(written.read_text())
    for key in ("health", "history", "storylines", "coalitions", "household_alliances", "clique_rivalries"):
        assert key in loaded
    assert loaded["health"]["living_adults"] == 1
    assert loaded["history"]["days_recorded"] == 1
    c.close()

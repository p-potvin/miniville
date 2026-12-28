"""API tests for /api/relations/dormant (v2.64)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_dormant_returns_idle_ties(tmp_path):
    p = tmp_path / "api_tdorm.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 2, day=1, trust_delta=15.0, reason="old_friend")
    trust_ledger.adjust_trust(c, 1, 3, day=25, trust_delta=5.0, reason="recent")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/dormant?limit=5&min_age_days=14")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["ties"]) == 1
    assert data["ties"][0]["b_name"] == "Bob"
    assert data["ties"][0]["days_idle"] == 24

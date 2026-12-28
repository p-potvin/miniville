"""API tests for /api/relations/cohesion (v2.48)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_cohesion_returns_town_pulse(tmp_path):
    p = tmp_path / "api_tcoh.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=2, trust_delta=15.0, reliability_delta=10.0, reason="favor")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/cohesion")
    assert resp.status_code == 200
    data = resp.json()
    assert data["living_pairs"] == 1
    assert data["high_trust_share"] == 1.0
    assert data["cohesion_score"] > 50.0

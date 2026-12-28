"""API tests for /api/relations/grudges (v2.24)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_grudges_returns_active_hotspots(tmp_path):
    p = tmp_path / "api_gw.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=9, trust_delta=-8.0, grudge_delta=14.0, reason="crime_victim")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/grudges?limit=10&min_grudge=10")
    assert resp.status_code == 200
    data = resp.json()
    assert data["grudges"][0]["reason"] == "crime_victim"
    assert data["grudges"][0]["grudge"] == 14.0

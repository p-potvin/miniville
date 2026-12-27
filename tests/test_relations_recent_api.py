"""API tests for /api/relations/recent (v2.20)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_recent_filters_by_min_day(tmp_path):
    p = tmp_path / "api_trc.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=8, trust_delta=7.0, reason="radio_interview")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/recent?limit=10&min_day=5")
    assert resp.status_code == 200
    data = resp.json()
    assert data["changes"][0]["reason"] == "radio_interview"
    assert data["changes"][0]["day"] == 8

"""API tests for /api/relations/reliability (v2.32)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_reliability_returns_rankings(tmp_path):
    p = tmp_path / "api_trel.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=4, reliability_delta=15.0, reason="youth_mentoring")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/reliability?limit=5")
    assert resp.status_code == 200
    data = resp.json()
    assert data["most_reliable"][0]["name"] == "Bob"
    assert data["most_reliable"][0]["avg_reliability"] == 65.0

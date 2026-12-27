"""API tests for /api/relations/leaderboard (v2.12)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_leaderboard_returns_bounded_rankings(tmp_path):
    p = tmp_path / "api_tlb.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=3, trust_delta=10.0, reason="neighborhood_kindness")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/leaderboard?limit=5")
    assert resp.status_code == 200
    data = resp.json()
    assert data["most_trusted"][0]["name"] == "Bob"
    assert len(data["most_distrusted"]) == 1

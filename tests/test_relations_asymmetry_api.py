"""API tests for /api/relations/asymmetry (v2.40)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_asymmetry_returns_lopsided_pairs(tmp_path):
    p = tmp_path / "api_tasym.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=5, trust_delta=25.0, reason="favor")
    trust_ledger.adjust_trust(c, 2, 1, day=5, trust_delta=-10.0, reason="suspicion")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/asymmetry?limit=10&min_gap=15")
    assert resp.status_code == 200
    data = resp.json()
    assert data["pairs"][0]["gap"] == 35.0
    assert data["pairs"][0]["more_trusting"] == "Alice"

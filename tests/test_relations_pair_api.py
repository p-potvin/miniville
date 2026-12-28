"""API tests for /api/relations/pair (v2.28)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_pair_returns_bidirectional_view(tmp_path):
    p = tmp_path / "api_tp.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=4, trust_delta=12.0, reason="harvest_share")
    trust_ledger.adjust_trust(c, 2, 1, day=4, trust_delta=6.0, reason="harvest_share")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/pair?a_id=1&b_id=2")
    assert resp.status_code == 200
    data = resp.json()
    assert data["a_name"] == "Alice"
    assert data["b_name"] == "Bob"
    assert data["mutual_trust"] == 59.0
    assert data["asymmetry"] == 6.0

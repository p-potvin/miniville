"""API tests for /api/relations/dyads (v2.16)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_dyads_returns_mutual_pairs(tmp_path):
    p = tmp_path / "api_tdy.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=3, trust_delta=10.0, reason="family_milestone")
    trust_ledger.adjust_trust(c, 2, 1, day=3, trust_delta=8.0, reason="family_milestone")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/dyads?limit=5")
    assert resp.status_code == 200
    data = resp.json()
    assert data["strongest_bonds"][0]["mutual_trust"] == 59.0
    assert len(data["hottest_rivalries"]) == 1

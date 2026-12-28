"""API tests for /api/relations/distribution (v2.36)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_distribution_returns_histogram(tmp_path):
    p = tmp_path / "api_tdist.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=2, trust_delta=35.0, reason="kin")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/distribution")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_pairs"] == 1
    assert data["buckets"][-1]["bucket"] == "devoted"
    assert data["buckets"][-1]["count"] == 1

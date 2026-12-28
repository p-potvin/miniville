"""API tests for /api/relations/bonds (v2.76)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_bonds_returns_strongest_pairs(tmp_path):
    p = tmp_path / "api_tbond.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 2, day=4, trust_delta=20.0, reliability_delta=10.0, reason="ally")
    trust_ledger.adjust_trust(c, 2, 1, day=4, trust_delta=20.0, reliability_delta=10.0, reason="ally")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/bonds?limit=5&min_trust=65&max_grudge=5")
    assert resp.status_code == 200
    data = resp.json()
    assert data["bonds"][0]["avg_trust"] == 70.0
    assert data["bonds"][0]["bond_strength"] == 100.0

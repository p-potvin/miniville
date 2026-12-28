"""API tests for /api/relations/fragile (v2.80)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_fragile_returns_gap_rows(tmp_path):
    p = tmp_path / "api_tfrag.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 2, day=4, trust_delta=20.0, reliability_delta=-15.0, reason="flake")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/fragile?limit=5&min_trust=60&max_reliability=45")
    assert resp.status_code == 200
    data = resp.json()
    assert data["fragile"][0]["b_name"] == "Bob"
    assert data["fragile"][0]["fragility_gap"] == 35.0

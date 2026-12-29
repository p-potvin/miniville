"""API tests for /api/relations/isolated (v2.84)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_isolated_lists_zero_ally_residents_first(tmp_path):
    p = tmp_path / "api_tiso.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 2, 1, day=4, trust_delta=15.0, reason="ally")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/isolated?limit=5&min_trust=55")
    assert resp.status_code == 200
    data = resp.json()
    assert data["residents"][0]["name"] == "Bob"
    assert data["residents"][0]["ally_count"] == 0
    assert data["residents"][1]["name"] == "Alice"
    assert data["residents"][1]["ally_count"] == 1

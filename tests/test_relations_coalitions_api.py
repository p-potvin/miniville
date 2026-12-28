"""API tests for /api/relations/coalitions (v2.60)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_coalitions_returns_shared_rival_pairs(tmp_path):
    p = tmp_path / "api_tcoal.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 3, day=4, grudge_delta=15.0, reason="feud")
    trust_ledger.adjust_trust(c, 2, 3, day=4, grudge_delta=12.0, reason="feud")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/coalitions?limit=5&min_grudge=10")
    assert resp.status_code == 200
    data = resp.json()
    assert data["coalitions"][0]["target_name"] == "Carol"
    assert data["coalitions"][0]["combined_grudge"] == 27.0

"""API tests for /api/relations/hotspots (v2.72)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_hotspots_returns_mutual_feuds(tmp_path):
    p = tmp_path / "api_thot.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 2, day=4, trust_delta=-10.0, grudge_delta=16.0, reason="feud")
    trust_ledger.adjust_trust(c, 2, 1, day=4, trust_delta=-10.0, grudge_delta=14.0, reason="feud")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/hotspots?limit=5&min_grudge=10")
    assert resp.status_code == 200
    data = resp.json()
    assert data["hotspots"][0]["mutual_feud"] is True
    assert data["hotspots"][0]["heat_score"] == 30.0

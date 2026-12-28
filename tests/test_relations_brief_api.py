"""API tests for /api/relations/brief (v2.68)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_brief_returns_unified_payload(tmp_path):
    p = tmp_path / "api_tbrief.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 3, day=4, grudge_delta=14.0, reason="feud")
    trust_ledger.adjust_trust(c, 2, 3, day=4, grudge_delta=11.0, reason="feud")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/brief?limit=5")
    assert resp.status_code == 200
    data = resp.json()
    assert data["cohesion"]["living_pairs"] == 2
    assert data["distribution"]["total_pairs"] == 2
    assert data["top_coalitions"][0]["target_name"] == "Carol"

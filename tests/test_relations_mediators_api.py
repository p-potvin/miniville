"""API tests for /api/relations/mediators (v2.56)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_mediators_returns_bridges(tmp_path):
    p = tmp_path / "api_tmed.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 3, day=4, trust_delta=20.0, reason="ally")
    trust_ledger.adjust_trust(c, 2, 3, day=4, trust_delta=20.0, reason="ally")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/mediators?a_id=1&b_id=2&limit=5&min_trust=60")
    assert resp.status_code == 200
    data = resp.json()
    assert data["mediators"][0]["name"] == "Carol"
    assert data["mediators"][0]["bridge_score"] == 70.0

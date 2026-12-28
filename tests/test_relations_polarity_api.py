"""API tests for /api/relations/polarity (v2.52)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_polarity_returns_spread_ranking(tmp_path):
    p = tmp_path / "api_tpol.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 3, day=4, trust_delta=30.0, reason="ally")
    trust_ledger.adjust_trust(c, 2, 3, day=4, trust_delta=-20.0, reason="rival")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/polarity?limit=5&min_raters=2")
    assert resp.status_code == 200
    data = resp.json()
    assert data["residents"][0]["name"] == "Carol"
    assert data["residents"][0]["spread"] == 50.0

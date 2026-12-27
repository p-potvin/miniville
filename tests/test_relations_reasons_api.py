"""API tests for /api/relations/reasons (v2.08)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_api_relations_reasons_returns_bounded_list(tmp_path):
    p = tmp_path / "api_tr.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('A', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('B', 30, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=4, trust_delta=3.0, reason="guild_masterpiece")
    c.commit()
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/relations/reasons?limit=10")
    assert resp.status_code == 200
    data = resp.json()
    assert data["reasons"][0]["reason"] == "guild_masterpiece"
    assert data["reasons"][0]["pair_count"] == 1

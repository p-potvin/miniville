"""Tests for Sourdough Bakery Co-op & Bread Exchange (v0.87)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import baking, db as dbmod
from miniville.ui.server import create_app


def _seed(tmp_path):
    p = tmp_path / "bk.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district, capacity) VALUES ('The Scenic Bean', 'food', 'Downtown', 20)")
    pid = c.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for nm in ("Ana", "Ben", "Cleo", "Dan"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json) VALUES (?, 35, 'F', 1, 0, '[\"baking\"]')", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, place_id, money_cents, hunger, fun, social) VALUES (?, ?, 9000, 40, 50, 50)", (aid, pid))
    c.commit()
    return p, c


def test_baking_conservation_and_api(tmp_path):
    p, c = _seed(tmp_path)
    before = c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"]
    res = baking.daily_baking(c, day=14, seed="bk", force=True)
    assert res["held"] is True
    assert c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"] == before
    c.commit()
    c.close()
    assert TestClient(create_app(p)).get("/api/baking").json()["total_swaps"] == 1

"""Tests for Heirloom Seed Library & Garden Swap (v0.93)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, seed_library
from miniville.ui.server import create_app


def _seed(tmp_path):
    p = tmp_path / "sl.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district, capacity) VALUES ('Town Library', 'civic', 'Downtown', 30)")
    pid = c.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for nm in ("Cara", "Dev", "Emi", "Finn"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json) VALUES (?, 37, 'F', 1, 0, '[\"gardening\"]')", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) VALUES (?, ?, 9000, 50, 50, 25)", (aid, pid))
    c.commit()
    return p, c


def test_seed_library_conservation_and_api(tmp_path):
    p, c = _seed(tmp_path)
    before = c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"]
    res = seed_library.daily_seed_library(c, day=95, seed="sl", force=True)
    assert res["held"] is True and res["packets_shared"] >= 2
    assert c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"] == before
    c.commit()
    c.close()
    assert TestClient(create_app(p)).get("/api/seed-library").json()["total_swaps"] == 1

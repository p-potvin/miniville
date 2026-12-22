"""Tests for Fix-It Repair Cafe & Tool-Mending Nights (v0.89)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, repair_cafe
from miniville.ui.server import create_app


def _seed(tmp_path):
    p = tmp_path / "rc.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district, capacity) VALUES ('Miniville Community Center', 'civic', 'Downtown', 40)")
    pid = c.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for nm in ("Quinn", "Rosa", "Sam", "Tess"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json) VALUES (?, 35, 'F', 1, 0, '[\"woodworking\"]')", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) VALUES (?, ?, 9000, 50, 50, 25)", (aid, pid))
    c.commit()
    return p, c


def test_repair_cafe_conservation_and_api(tmp_path):
    p, c = _seed(tmp_path)
    before = c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"]
    res = repair_cafe.daily_repair_cafe(c, day=12, seed="rc", force=True)
    assert res["held"] is True and res["items_repaired"] >= 2
    assert c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"] == before
    c.commit()
    c.close()
    assert TestClient(create_app(p)).get("/api/repair-cafe").json()["total_sessions"] == 1

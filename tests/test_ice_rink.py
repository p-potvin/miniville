"""Tests for Seasonal Pond Skate & Roller Social (v0.92)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, ice_rink
from miniville.ui.server import create_app


def _seed(tmp_path):
    p = tmp_path / "ir.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district, capacity) VALUES ('Lakeshore Marina', 'public', 'Harbor', 40)")
    pid = c.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for nm in ("Yara", "Zack", "Ada", "Ben"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json) VALUES (?, 29, 'F', 1, 0, '[\"skating\"]')", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) VALUES (?, ?, 9000, 50, 50, 25)", (aid, pid))
    c.execute("INSERT OR REPLACE INTO weather_days (day, condition, temp_f, severity) VALUES (15, 'clear', 24.0, 0)")
    c.commit()
    return p, c


def test_ice_rink_conservation_and_api(tmp_path):
    p, c = _seed(tmp_path)
    before = c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"]
    res = ice_rink.daily_ice_rink(c, day=15, seed="ir", force=True)
    assert res["held"] is True and res["mode"] == "pond_ice"
    assert c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"] == before
    c.commit()
    c.close()
    assert TestClient(create_app(p)).get("/api/ice-rink").json()["total_sessions"] == 1

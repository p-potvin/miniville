"""Tests for Town Trivia Night & Pub Quiz League (v0.99)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trivia_night
from miniville.ui.server import create_app


def _seed(tmp_path):
    p = tmp_path / "tn.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district, capacity) VALUES ('Riverside Diner', 'public', 'Downtown', 35)")
    pid = c.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for nm in ("Sora", "Theo", "Uma", "Vince"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json) VALUES (?, 30, 'F', 1, 0, '[\"trivia\"]')", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) VALUES (?, ?, 9000, 50, 50, 25)", (aid, pid))
    c.commit()
    return p, c


def test_trivia_night_conservation_and_api(tmp_path):
    p, c = _seed(tmp_path)
    before = c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"]
    res = trivia_night.daily_trivia_night(c, day=30, seed="tn", force=True)
    assert res["held"] is True and res["pot_cents"] >= 300
    assert c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"] == before
    c.commit()
    c.close()
    assert TestClient(create_app(p)).get("/api/trivia-night").json()["total_nights"] == 1

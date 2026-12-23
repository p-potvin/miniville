"""Tests for Rooftop Stargazing & Comet Watch (v0.97)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, stargazing
from miniville.ui.server import create_app


def _seed(tmp_path):
    p = tmp_path / "sg.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district, capacity) VALUES ('Lush Meadow Park', 'public', 'Greenhill', 40)")
    pid = c.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for nm in ("Omar", "Priya", "Quincy", "Rina"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json) VALUES (?, 34, 'F', 1, 0, '[\"astronomy\"]')", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) VALUES (?, ?, 9000, 50, 50, 25)", (aid, pid))
    c.execute("INSERT OR REPLACE INTO weather_days (day, condition, temp_f, severity) VALUES (210, 'clear', 60.0, 0)")
    c.commit()
    return p, c


def test_stargazing_conservation_and_api(tmp_path):
    p, c = _seed(tmp_path)
    before = c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"]
    res = stargazing.daily_stargazing(c, day=210, seed="sg", force=True)
    assert res["held"] is True and res["mode"] == "telescope_watch"
    assert c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"] == before
    c.commit()
    c.close()
    assert TestClient(create_app(p)).get("/api/stargazing").json()["total_nights"] == 1

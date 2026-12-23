"""Tests for Meadow Kite Flyers & Wind Festival (v0.95)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, kite_club
from miniville.ui.server import create_app


def _seed(tmp_path):
    p = tmp_path / "kc.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district, capacity) VALUES ('Lush Meadow Park', 'public', 'Greenhill', 40)")
    pid = c.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for nm in ("Gina", "Hugo", "Iris", "Jack"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json) VALUES (?, 28, 'F', 1, 0, '[\"outdoors\"]')", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) VALUES (?, ?, 9000, 50, 50, 25)", (aid, pid))
    c.execute("INSERT OR REPLACE INTO weather_days (day, condition, temp_f, severity) VALUES (130, 'breezy', 68.0, 0)")
    c.commit()
    return p, c


def test_kite_club_conservation_and_api(tmp_path):
    p, c = _seed(tmp_path)
    before = c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"]
    res = kite_club.daily_kite_club(c, day=130, seed="kc", force=True)
    assert res["held"] is True and res["mode"] == "outdoor_meadow"
    assert c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"] == before
    c.commit()
    c.close()
    assert TestClient(create_app(p)).get("/api/kite-club").json()["total_meets"] == 1

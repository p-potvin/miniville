"""Tests for unified community calendar across all 20 clubs (v1.01)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import baking, community_calendar, db as dbmod, trivia_night
from miniville.ui.server import create_app


def _seed(tmp_path):
    p = tmp_path / "cal.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district, capacity) VALUES ('Riverside Diner', 'public', 'Downtown', 35)")
    pid = c.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for nm in ("Alex", "Blake", "Cora", "Drew"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json) VALUES (?, 30, 'F', 1, 0, '[\"baking\",\"trivia\"]')", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress, hunger) VALUES (?, ?, 9000, 50, 50, 25, 30)", (aid, pid))
    c.commit()
    return p, c


def test_community_calendar_timeline_and_filter(tmp_path):
    p, c = _seed(tmp_path)
    baking.daily_baking(c, day=10, seed="cal", force=True)
    trivia_night.daily_trivia_night(c, day=25, seed="cal", force=True)
    c.commit()

    cal = community_calendar.unified_timeline(c, limit=10)
    assert cal["total_clubs"] == 20
    assert cal["count"] == 2
    assert cal["events"][0]["club"] == "trivia_night"
    assert cal["events"][1]["club"] == "baking"

    filtered = community_calendar.unified_timeline(c, limit=10, club="baking")
    assert filtered["count"] == 1
    assert filtered["events"][0]["club"] == "baking"
    c.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/community-calendar?limit=10")
    assert resp.status_code == 200
    assert resp.json()["count"] == 2
    assert client.get("/api/community-calendar?club=trivia_night").json()["count"] == 1

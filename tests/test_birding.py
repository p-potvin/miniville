"""Tests for Audubon Birding Circle & Migration Almanac (v0.77)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import birding, db as dbmod
from miniville.ui.server import create_app


def _seed_world(tmp_path, condition: str = "clear"):
    db_path = tmp_path / "bird.db"
    conn = dbmod.connect(db_path)
    conn.execute(
        "INSERT INTO places (name, kind, district, capacity) VALUES (?, ?, ?, ?)",
        ("Lush Meadow Park", "public", "Greenhill", 30),
    )
    place_id = conn.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for name in ("Wren", "Xander", "Yara", "Zeke"):
        conn.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json, skills_json) "
            "VALUES (?, 44, 'F', 1, 0, '[\"birding\", \"nature\"]', '[\"photography\"]')",
            (name,),
        )
        aid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            "INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) "
            "VALUES (?, ?, 11000, 50, 50, 25)",
            (aid, place_id),
        )
    conn.execute(
        "INSERT OR REPLACE INTO weather_days (day, condition, temp_f, severity) "
        "VALUES (80, ?, 55.0, 0)",
        (condition,),
    )
    conn.commit()
    return db_path, conn


def _wallet_sum(conn) -> int:
    return int(conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"])


def test_birding_walk_and_conservation(tmp_path):
    _, conn = _seed_world(tmp_path, condition="clear")
    before = _wallet_sum(conn)
    res = birding.daily_birding(conn, day=80, seed="b1", force=True)
    assert res["held"] is True
    assert res["mode"] == "dawn_walk"
    assert _wallet_sum(conn) == before


def test_birding_indoor_talk_on_storm(tmp_path):
    _, conn = _seed_world(tmp_path, condition="storm")
    res = birding.daily_birding(conn, day=80, seed="b2", force=True)
    assert res["held"] is True
    assert res["mode"] == "indoor_talk"
    assert res["is_rare"] is False


def test_birding_api_endpoint(tmp_path):
    db_path, conn = _seed_world(tmp_path, condition="clear")
    birding.daily_birding(conn, day=80, seed="api", force=True)
    conn.commit()
    conn.close()

    client = TestClient(create_app(db_path))
    resp = client.get("/api/birding")
    assert resp.status_code == 200
    assert resp.json()["total_walks"] == 1

"""Tests for Classic Film Society & Outdoor Movie Nights (v0.80)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import cinema, db as dbmod
from miniville.ui.server import create_app


def _seed_world(tmp_path, condition: str = "clear"):
    db_path = tmp_path / "cin.db"
    conn = dbmod.connect(db_path)
    conn.execute("UPDATE town_account SET balance_cents = 500000 WHERE id = 1")
    conn.execute(
        "INSERT INTO places (name, kind, district, capacity) VALUES (?, ?, ?, ?)",
        ("Lush Meadow Park", "public", "Greenhill", 40),
    )
    place_id = conn.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for name in ("Avery", "Blake", "Casey", "Drew", "Emery"):
        conn.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json, skills_json) "
            "VALUES (?, 31, 'F', 1, 0, '[\"film\", \"movies\"]', '[\"storytelling\"]')",
            (name,),
        )
        aid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            "INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) "
            "VALUES (?, ?, 10000, 50, 50, 25)",
            (aid, place_id),
        )
    conn.execute(
        "INSERT OR REPLACE INTO weather_days (day, condition, temp_f, severity) "
        "VALUES (180, ?, 72.0, 0)",
        (condition,),
    )
    conn.commit()
    return db_path, conn


def _total_money(conn) -> int:
    wallets = conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"]
    town = conn.execute("SELECT balance_cents FROM town_account WHERE id = 1").fetchone()["balance_cents"]
    return int(wallets) + int(town)


def test_cinema_outdoor_and_conservation(tmp_path):
    _, conn = _seed_world(tmp_path, condition="clear")
    before = _total_money(conn)
    res = cinema.daily_cinema(conn, day=180, seed="c1", force=True)
    assert res["screened"] is True
    assert res["mode"] == "outdoor_lawn"
    assert _total_money(conn) == before


def test_cinema_indoor_on_rain(tmp_path):
    _, conn = _seed_world(tmp_path, condition="rain")
    res = cinema.daily_cinema(conn, day=180, seed="c2", force=True)
    assert res["screened"] is True
    assert res["mode"] == "indoor_theater"


def test_cinema_api_endpoint(tmp_path):
    db_path, conn = _seed_world(tmp_path, condition="clear")
    cinema.daily_cinema(conn, day=180, seed="api", force=True)
    conn.commit()
    conn.close()

    client = TestClient(create_app(db_path))
    resp = client.get("/api/cinema")
    assert resp.status_code == 200
    assert resp.json()["total_screenings"] == 1

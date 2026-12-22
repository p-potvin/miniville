"""Tests for Lakeshore Anglers' Club & Sailboat Regattas (v0.72)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, marina
from miniville.ui.server import create_app


def _seed_world(tmp_path, condition: str = "clear"):
    db_path = tmp_path / "m.db"
    conn = dbmod.connect(db_path)
    conn.execute("UPDATE town_account SET balance_cents = 500000 WHERE id = 1")
    conn.execute(
        "INSERT INTO places (name, kind, district, capacity) VALUES (?, ?, ?, ?)",
        ("Lakeshore Marina", "leisure", "Lakeshore", 30),
    )
    place_id = conn.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for name in ("Eve", "Frank", "Grace", "Hank", "Iris"):
        conn.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json, skills_json) "
            "VALUES (?, 35, 'F', 1, 0, '[\"fishing\", \"sailing\"]', '[\"boating\"]')",
            (name,),
        )
        aid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            "INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) "
            "VALUES (?, ?, 10000, 50, 50, 30)",
            (aid, place_id),
        )
    conn.execute(
        "INSERT OR REPLACE INTO weather_days (day, condition, temp_f, severity) "
        "VALUES (120, ?, 68.0, 0)",
        (condition,),
    )
    conn.commit()
    return db_path, conn


def _total_money(conn) -> int:
    wallets = conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"]
    town = conn.execute("SELECT balance_cents FROM town_account WHERE id = 1").fetchone()["balance_cents"]
    return int(wallets) + int(town)


def test_marina_completed_and_conserved(tmp_path):
    _, conn = _seed_world(tmp_path, condition="clear")
    before = _total_money(conn)
    res = marina.daily_marina(conn, day=120, seed="s1", force=True)
    assert res["held"] is True
    assert res["status"] == "completed"
    assert res["dock_fees_cents"] > 0
    assert _total_money(conn) == before


def test_marina_weather_hold_on_storm(tmp_path):
    _, conn = _seed_world(tmp_path, condition="storm")
    before = _total_money(conn)
    res = marina.daily_marina(conn, day=120, seed="s1", force=True)
    assert res["held"] is True
    assert res["status"] == "weather_hold"
    assert _total_money(conn) == before


def test_marina_api_endpoint(tmp_path):
    db_path, conn = _seed_world(tmp_path, condition="clear")
    marina.daily_marina(conn, day=120, seed="api", force=True)
    conn.commit()
    conn.close()

    client = TestClient(create_app(db_path))
    resp = client.get("/api/marina")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_events"] == 1
    assert data["completed_events"] == 1

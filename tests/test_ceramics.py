"""Tests for Pottery Kiln & Town Ceramics Studio (v0.76)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import ceramics, db as dbmod
from miniville.ui.server import create_app


def _seed_world(tmp_path):
    db_path = tmp_path / "c.db"
    conn = dbmod.connect(db_path)
    conn.execute(
        "INSERT INTO places (name, kind, district, capacity) VALUES (?, ?, ?, ?)",
        ("Miniville Community Center", "civic", "Downtown", 25),
    )
    place_id = conn.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for name in ("Sam", "Tina", "Uma", "Vic"):
        conn.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json, skills_json) "
            "VALUES (?, 38, 'F', 1, 0, '[\"pottery\", \"ceramics\"]', '[\"crafting\"]')",
            (name,),
        )
        aid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            "INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) "
            "VALUES (?, ?, 15000, 50, 50, 25)",
            (aid, place_id),
        )
    conn.commit()
    return db_path, conn


def _wallet_sum(conn) -> int:
    return int(conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"])


def test_ceramics_firing_conserves_money(tmp_path):
    _, conn = _seed_world(tmp_path)
    before = _wallet_sum(conn)
    for d in (12, 30, 48):
        res = ceramics.daily_ceramics(conn, day=d, seed="kiln", force=True)
        assert res["fired"] is True
        assert _wallet_sum(conn) == before

    summ = ceramics.ceramics_summary(conn)
    assert summ["total_firings"] == 3


def test_ceramics_api_endpoint(tmp_path):
    db_path, conn = _seed_world(tmp_path)
    ceramics.daily_ceramics(conn, day=12, seed="api", force=True)
    conn.commit()
    conn.close()

    client = TestClient(create_app(db_path))
    resp = client.get("/api/ceramics")
    assert resp.status_code == 200
    assert resp.json()["total_firings"] == 1

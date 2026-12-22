"""Tests for River Lantern Vigil & Seasonal Solstice Walk (v0.82)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, lanterns
from miniville.ui.server import create_app


def _seed_world(tmp_path):
    db_path = tmp_path / "l.db"
    conn = dbmod.connect(db_path)
    conn.execute(
        "INSERT INTO places (name, kind, district, capacity) VALUES (?, ?, ?, ?)",
        ("Lakeshore Marina", "leisure", "Lakeshore", 30),
    )
    place_id = conn.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for name in ("Jude", "Kaye", "Liam", "Mona", "Nora"):
        conn.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 36, 'F', 1, 0)",
            (name,),
        )
        aid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            "INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) "
            "VALUES (?, ?, 10000, 50, 50, 40)",
            (aid, place_id),
        )
    conn.commit()
    return db_path, conn


def _wallet_sum(conn) -> int:
    return int(conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"])


def test_lanterns_solstice_and_conservation(tmp_path):
    _, conn = _seed_world(tmp_path)
    before = _wallet_sum(conn)
    res = lanterns.daily_lanterns(conn, day=355, seed="sol")
    assert res["held"] is True
    assert res["occasion"] == "winter_solstice"
    assert _wallet_sum(conn) == before


def test_lanterns_api_endpoint(tmp_path):
    db_path, conn = _seed_world(tmp_path)
    lanterns.daily_lanterns(conn, day=171, seed="api", force=True)
    conn.commit()
    conn.close()

    client = TestClient(create_app(db_path))
    resp = client.get("/api/lanterns")
    assert resp.status_code == 200
    assert resp.json()["total_vigils"] == 1

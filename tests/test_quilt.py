"""Tests for Community Quilt Bee & Heirloom Patchwork Guild (v0.78)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, quilt
from miniville.ui.server import create_app


def _seed_world(tmp_path):
    db_path = tmp_path / "q.db"
    conn = dbmod.connect(db_path)
    conn.execute(
        "INSERT INTO places (name, kind, district, capacity) VALUES (?, ?, ?, ?)",
        ("Miniville Community Center", "civic", "Downtown", 30),
    )
    place_id = conn.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for age, name in ((34, "Ada"), (68, "Bea"), (45, "Cora"), (29, "Dana"), (52, "Ella")):
        conn.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json, skills_json) "
            "VALUES (?, ?, 'F', 1, 0, '[\"quilting\", \"sewing\"]', '[\"crafts\"]')",
            (name, age),
        )
        aid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            "INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) "
            "VALUES (?, ?, 10000, 50, 50, 30)",
            (aid, place_id),
        )
    conn.commit()
    return db_path, conn


def _wallet_sum(conn) -> int:
    return int(conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"])


def test_quilt_bee_conserves_money(tmp_path):
    _, conn = _seed_world(tmp_path)
    before = _wallet_sum(conn)
    res = quilt.daily_quilt(conn, day=350, seed="q1", force=True)
    assert res["held"] is True
    assert res["occasion"] == "winter_warmth"
    assert _wallet_sum(conn) == before


def test_quilt_api_endpoint(tmp_path):
    db_path, conn = _seed_world(tmp_path)
    quilt.daily_quilt(conn, day=100, seed="api", force=True)
    conn.commit()
    conn.close()

    client = TestClient(create_app(db_path))
    resp = client.get("/api/quilt")
    assert resp.status_code == 200
    assert resp.json()["total_bees"] == 1

"""Tests for Cider Press, Pickling & Fermentation Cellar (v0.81)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, fermentation
from miniville.ui.server import create_app


def _seed_world(tmp_path):
    db_path = tmp_path / "ferm.db"
    conn = dbmod.connect(db_path)
    conn.execute(
        "INSERT INTO places (name, kind, district, capacity) VALUES (?, ?, ?, ?)",
        ("Old Mill Tavern", "food", "Old Mill Quarter", 24),
    )
    place_id = conn.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for name in ("Faye", "Gabe", "Holly", "Ivan"):
        conn.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json, skills_json) "
            "VALUES (?, 39, 'F', 1, 0, '[\"cooking\", \"canning\"]', '[\"baking\"]')",
            (name,),
        )
        aid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            "INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress, hunger) "
            "VALUES (?, ?, 10000, 50, 50, 25, 40)",
            (aid, place_id),
        )
    conn.commit()
    return db_path, conn


def _wallet_sum(conn) -> int:
    return int(conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"])


def test_fermentation_batch_conserves_money(tmp_path):
    _, conn = _seed_world(tmp_path)
    before = _wallet_sum(conn)
    res = fermentation.daily_fermentation(conn, day=260, seed="f1", force=True)
    assert res["released"] is True
    assert _wallet_sum(conn) == before


def test_fermentation_api_endpoint(tmp_path):
    db_path, conn = _seed_world(tmp_path)
    fermentation.daily_fermentation(conn, day=260, seed="api", force=True)
    conn.commit()
    conn.close()

    client = TestClient(create_app(db_path))
    resp = client.get("/api/fermentation")
    assert resp.status_code == 200
    assert resp.json()["total_batches"] == 1

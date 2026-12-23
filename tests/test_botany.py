"""Tests for Botanical Conservatory & Town Apiary (v0.73)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import botany, db as dbmod
from miniville.ui.server import create_app


def _seed_world(tmp_path):
    db_path = tmp_path / "b.db"
    conn = dbmod.connect(db_path)
    conn.execute(
        "INSERT INTO places (name, kind, district, capacity) VALUES (?, ?, ?, ?)",
        ("Greenhill Conservatory", "public", "Greenhill", 24),
    )
    place_id = conn.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for name in ("Jules", "Kira", "Leo", "Mina", "Nate"):
        conn.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json, skills_json) "
            "VALUES (?, 41, 'F', 1, 0, '[\"gardening\", \"beekeeping\"]', '[\"botany\"]')",
            (name,),
        )
        aid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            "INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) "
            "VALUES (?, ?, 12000, 50, 50, 25)",
            (aid, place_id),
        )
    conn.commit()
    return db_path, conn


def _wallet_sum(conn) -> int:
    return int(conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"])


def test_botany_conservation_across_seasons(tmp_path):
    _, conn = _seed_world(tmp_path)
    before = _wallet_sum(conn)
    for day in (15, 190, 250, 355):
        res = botany.daily_botany(conn, day=day, seed="bot", force=True)
        assert res["held"] is True
        assert _wallet_sum(conn) == before

    summ = botany.botany_summary(conn)
    assert summ["total_events"] == 4
    assert 0.0 <= summ["avg_hive_health"] <= 100.0


def test_botany_api_endpoint(tmp_path):
    db_path, conn = _seed_world(tmp_path)
    botany.daily_botany(conn, day=200, seed="api", force=True)
    conn.commit()
    conn.close()

    client = TestClient(create_app(db_path))
    resp = client.get("/api/botany")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_events"] == 1
    assert len(data["events"]) == 1

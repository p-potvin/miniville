"""Tests for Town Darkroom, Photography Circle & Postcard Press (v0.74)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, postcards
from miniville.ui.server import create_app


def _seed_world(tmp_path, condition: str = "clear"):
    db_path = tmp_path / "p.db"
    conn = dbmod.connect(db_path)
    conn.execute(
        "INSERT INTO places (name, kind, district, capacity) VALUES (?, ?, ?, ?)",
        ("Old Mill Bridge", "public", "Old Mill Quarter", 18),
    )
    place_id = conn.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for name in ("Omar", "Pia", "Quinn", "Rosa"):
        conn.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json, skills_json) "
            "VALUES (?, 29, 'F', 1, 0, '[\"photography\", \"art\"]', '[\"journalism\"]')",
            (name,),
        )
        aid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            "INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) "
            "VALUES (?, ?, 9000, 50, 50, 20)",
            (aid, place_id),
        )
    conn.execute(
        "INSERT OR REPLACE INTO weather_days (day, condition, temp_f, severity) "
        "VALUES (45, ?, 42.0, 2)",
        (condition,),
    )
    conn.commit()
    return db_path, conn


def _wallet_sum(conn) -> int:
    return int(conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"])


def test_postcards_conserved_and_gazette_feature(tmp_path):
    _, conn = _seed_world(tmp_path, condition="fog")
    before = _wallet_sum(conn)
    res = postcards.daily_postcards(conn, day=45, seed="pc", force=True)
    assert res["published"] is True
    assert res["subject_kind"] == "weather_moment"
    assert res["published_in_gazette"] is True
    assert _wallet_sum(conn) == before


def test_postcards_api_endpoint(tmp_path):
    db_path, conn = _seed_world(tmp_path, condition="clear")
    postcards.daily_postcards(conn, day=45, seed="api", force=True)
    conn.commit()
    conn.close()

    client = TestClient(create_app(db_path))
    resp = client.get("/api/postcards")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_series"] == 1
    assert len(data["postcards"]) == 1

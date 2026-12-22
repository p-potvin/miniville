"""Tests for Vinyl Record Swap & Listening Lounge (v0.96)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, vinyl_swap
from miniville.ui.server import create_app


def _seed(tmp_path):
    p = tmp_path / "vs.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district, capacity) VALUES ('Grand Theater', 'leisure', 'Downtown', 40)")
    pid = c.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for nm in ("Kate", "Leo", "Mina", "Noah"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json) VALUES (?, 32, 'F', 1, 0, '[\"music\"]')", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) VALUES (?, ?, 9000, 50, 50, 25)", (aid, pid))
    c.commit()
    return p, c


def test_vinyl_swap_conservation_and_api(tmp_path):
    p, c = _seed(tmp_path)
    before = c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"]
    res = vinyl_swap.daily_vinyl_swap(c, day=44, seed="vs", force=True)
    assert res["held"] is True
    assert c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"] == before
    c.commit()
    c.close()
    assert TestClient(create_app(p)).get("/api/vinyl-swap").json()["total_swaps"] == 1

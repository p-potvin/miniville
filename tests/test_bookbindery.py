"""Tests for Hand-Bound Bookbindery & Town Zine Press (v0.91)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import bookbindery, db as dbmod
from miniville.ui.server import create_app


def _seed(tmp_path):
    p = tmp_path / "bb.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district, capacity) VALUES ('Town Library', 'civic', 'Downtown', 30)")
    pid = c.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for nm in ("Uma", "Victor", "Wendy", "Xander"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json) VALUES (?, 31, 'F', 1, 0, '[\"reading\"]')", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) VALUES (?, ?, 9000, 50, 50, 25)", (aid, pid))
    c.commit()
    return p, c


def test_bookbindery_conservation_and_api(tmp_path):
    p, c = _seed(tmp_path)
    before = c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"]
    res = bookbindery.daily_bookbindery(c, day=20, seed="bb", force=True)
    assert res["held"] is True
    assert c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"] == before
    c.commit()
    c.close()
    assert TestClient(create_app(p)).get("/api/bookbindery").json()["total_editions"] == 1

"""Tests for Town Chess & Tabletop League (v0.71)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, tabletop
from miniville.ui.server import create_app


def _seed_world(tmp_path, town_balance: int = 1_000_000):
    db_path = tmp_path / "t.db"
    conn = dbmod.connect(db_path)
    conn.execute("UPDATE town_account SET balance_cents = ? WHERE id = 1", (town_balance,))
    conn.execute(
        "INSERT INTO places (name, kind, district, capacity) VALUES (?, ?, ?, ?)",
        ("Miniville Public Library", "public", "Downtown", 20),
    )
    place_id = conn.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for i, name in enumerate(("Alice", "Bob", "Carol", "Dave"), start=1):
        conn.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, hobbies_json, skills_json, traits_json) "
            "VALUES (?, 32, 'F', 1, 0, ?, ?, ?)",
            (name, '["chess", "reading"]', '["strategy"]', '["analytical"]'),
        )
        aid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            "INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress) "
            "VALUES (?, ?, 10000, 50, 50, 30)",
            (aid, place_id),
        )
    conn.commit()
    return db_path, conn


def _total_money(conn) -> int:
    wallets = conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"]
    town = conn.execute("SELECT balance_cents FROM town_account WHERE id = 1").fetchone()["balance_cents"]
    return int(wallets) + int(town)


def test_tabletop_match_and_money_conservation(tmp_path):
    _, conn = _seed_world(tmp_path)
    before = _total_money(conn)

    res = tabletop.daily_tabletop(conn, day=10, seed="s1", force=True)
    assert res["played"] is True
    assert _total_money(conn) == before

    summ = tabletop.tabletop_summary(conn)
    assert summ["total_matches"] == 1
    assert summ["total_players"] == 2
    assert len(summ["leaderboard"]) == 2


def test_tabletop_monthly_tournament_respects_purse_gate(tmp_path):
    (tmp_path / "rich").mkdir(exist_ok=True)
    _, conn_rich = _seed_world(tmp_path / "rich", town_balance=600_000)
    before_rich = _total_money(conn_rich)
    res_rich = tabletop.daily_tabletop(conn_rich, day=28, seed="tourney", force=True)
    assert res_rich["played"] is True
    assert _total_money(conn_rich) == before_rich

    (tmp_path / "poor").mkdir(exist_ok=True)
    _, conn_poor = _seed_world(tmp_path / "poor", town_balance=100_000)
    before_poor = _total_money(conn_poor)
    res_poor = tabletop.daily_tabletop(conn_poor, day=28, seed="tourney", force=True)
    assert res_poor["played"] is True
    assert res_poor["stakes_kind"] != "town_purse"
    assert _total_money(conn_poor) == before_poor


def test_tabletop_api_endpoint(tmp_path):
    db_path, conn = _seed_world(tmp_path)
    tabletop.daily_tabletop(conn, day=5, seed="api", force=True)
    conn.commit()
    conn.close()

    client = TestClient(create_app(db_path))
    resp = client.get("/api/tabletop")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_matches"] == 1
    assert len(data["matches"]) == 1
    assert len(data["leaderboard"]) == 2

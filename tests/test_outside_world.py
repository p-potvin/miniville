"""Cross-module integration tests for outside_world (v2.92-v2.94)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import cli, db as dbmod, outside_world
from miniville.ui.server import create_app


def _total_money(conn) -> int:
    wallets = conn.execute(
        "SELECT COALESCE(SUM(money_cents), 0) AS s FROM agent_state"
    ).fetchone()["s"]
    purse = conn.execute(
        "SELECT COALESCE(balance_cents, 0) AS s FROM town_account WHERE id = 1"
    ).fetchone()["s"]
    return int(wallets) + int(purse)


def _seed_town(conn):
    conn.execute(
        "INSERT INTO places(id, name, kind, district) VALUES (1, 'Harbor Market', 'workplace', 'Lakeshore')"
    )
    conn.execute(
        "INSERT INTO places(id, name, kind, district) VALUES (2, 'Town Bakery', 'workplace', 'Downtown')"
    )
    for aid, name, place_id in ((1, "Alice", 1), (2, "Bob", 2)):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (?, ?, 35, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, 50000)",
            (aid,),
        )
        conn.execute(
            "INSERT INTO jobs(agent_id, place_id, role, wage_cents, shift_start, shift_end) VALUES (?, ?, 'clerk', 12000, 16, 32)",
            (aid, place_id),
        )
    conn.execute("INSERT OR IGNORE INTO town_account(id, balance_cents) VALUES (1, 100000)")


def test_outside_world_weather_disruption_and_conservation(tmp_path):
    p = tmp_path / "ow_storm.db"
    conn = dbmod.connect(p)
    _seed_town(conn)

    # Clear day vs severe blizzard day
    conn.execute("INSERT INTO weather_days(day, condition, temp_f, severity) VALUES (10, 'clear', 68, 0)")
    conn.execute("INSERT INTO weather_days(day, condition, temp_f, severity) VALUES (11, 'blizzard', 12, 2)")

    before_total = _total_money(conn)
    clear_res = outside_world.daily_outside_pulse(conn, day=10, tick=240, seed="ow-test")
    storm_res = outside_world.daily_outside_pulse(conn, day=11, tick=264, seed="ow-test")

    assert _total_money(conn) == before_total
    assert 0.50 <= clear_res["supply_index"] <= 1.50
    assert 0.85 <= clear_res["price_multiplier"] <= 1.30
    assert clear_res["stewards_updated"] == 2
    assert storm_res["weather_condition"] == "blizzard"
    assert storm_res["weather_severity"] == 2
    assert storm_res["freight_status"] in ("delayed", "halted")
    assert storm_res["visitors"] <= clear_res["visitors"]
    assert -1.0 <= storm_res["migration_pressure"] <= 1.0
    conn.close()


def test_outside_world_api_and_cli(tmp_path, capsys):
    p = tmp_path / "ow_api.db"
    conn = dbmod.connect(p)
    _seed_town(conn)
    conn.execute("INSERT INTO weather_days(day, condition, temp_f, severity) VALUES (5, 'clear', 72, 0)")
    outside_world.daily_outside_pulse(conn, day=5, tick=120, seed="ow-api")
    conn.commit()
    conn.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/outside/status?limit=5")
    assert resp.status_code == 200
    data = resp.json()
    assert data["latest"]["day"] == 5
    assert len(data["history"]) == 1

    rc = cli.main(["--db", str(p), "outside-world", "--limit", "5"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Outside World Pulse" in out
    assert "Day   5" in out

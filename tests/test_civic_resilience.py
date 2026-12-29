"""Cross-module integration tests for civic_resilience (v2.95-v2.98)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import civic_resilience, cli, db as dbmod, outside_world
from miniville.ui.server import create_app


def _total_money(conn) -> int:
    wallets = conn.execute(
        "SELECT COALESCE(SUM(money_cents), 0) AS s FROM agent_state"
    ).fetchone()["s"]
    purse = conn.execute(
        "SELECT COALESCE(balance_cents, 0) AS s FROM town_account WHERE id = 1"
    ).fetchone()["s"]
    return int(wallets) + int(purse)


def _seed_resilience_town(conn, purse_cents: int = 500000):
    for aid, name in ((1, "Alice"), (2, "Bob"), (3, "Cara")):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (?, ?, 34, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents, stress) VALUES (?, 50000, 30.0)",
            (aid,),
        )
        conn.execute(
            "INSERT INTO fire_brigade(agent_id, district, role, drills_completed, rescues_count, joined_tick) "
            "VALUES (?, 'Downtown', 'volunteer', 2, 0, 0)",
            (aid,),
        )
    conn.execute(
        "INSERT OR REPLACE INTO town_account(id, balance_cents) VALUES (1, ?)",
        (purse_cents,),
    )


def test_emergency_response_mobilizes_brigade_and_respects_cooldown(tmp_path):
    p = tmp_path / "cr_emerg.db"
    conn = dbmod.connect(p)
    _seed_resilience_town(conn)

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS utility_days (
            day INTEGER PRIMARY KEY,
            demand_mw REAL, supply_mw REAL, renewable_pct REAL,
            grid_status TEXT, outage_district TEXT,
            maintenance_cents INTEGER, rebate_cents INTEGER, note TEXT
        )
        """
    )
    conn.execute(
        "INSERT INTO utility_days(day, demand_mw, supply_mw, renewable_pct, grid_status, outage_district) "
        "VALUES (10, 5.2, 4.1, 45.0, 'brownout', 'Downtown')"
    )
    conn.execute(
        "INSERT INTO utility_days(day, demand_mw, supply_mw, renewable_pct, grid_status, outage_district) "
        "VALUES (11, 5.2, 4.1, 45.0, 'brownout', 'Downtown')"
    )

    res1 = civic_resilience.daily_resilience_tick(conn, day=10, tick=240)
    assert res1["emergency_responses"] == 1
    assert res1["upgrade_unlocked"] is None  # min_day for first upgrade is 15

    rescues = int(conn.execute("SELECT SUM(rescues_count) AS s FROM fire_brigade").fetchone()["s"])
    assert rescues == 3
    stress = float(conn.execute("SELECT stress FROM agent_state WHERE agent_id=1").fetchone()["stress"])
    assert stress < 30.0

    # Cooldown prevents immediate repeat on day 11
    res2 = civic_resilience.daily_resilience_tick(conn, day=11, tick=264)
    assert res2["emergency_responses"] == 0
    conn.close()


def test_modernization_conserves_money_and_feeds_outside_world(tmp_path):
    p = tmp_path / "cr_mod.db"
    conn = dbmod.connect(p)
    _seed_resilience_town(conn, purse_cents=600000)

    before_total = _total_money(conn)
    r1 = civic_resilience.daily_resilience_tick(conn, day=20, tick=480)
    assert r1["upgrade_unlocked"] == "municipal_battery_bank"
    assert civic_resilience.is_upgrade_active(conn, "municipal_battery_bank")
    assert _total_money(conn) == before_total

    # Too soon for next upgrade (cooldown 10 days)
    r_wait = civic_resilience.daily_resilience_tick(conn, day=25, tick=600)
    assert r_wait["upgrade_unlocked"] is None

    r2 = civic_resilience.daily_resilience_tick(conn, day=40, tick=960)
    assert r2["upgrade_unlocked"] == "fiber_mesh_backbone"
    assert _total_money(conn) == before_total

    r3 = civic_resilience.daily_resilience_tick(conn, day=65, tick=1560)
    assert r3["upgrade_unlocked"] == "autonomous_freight_shuttle"
    assert _total_money(conn) == before_total

    # Verify outside_world runs cleanly with shuttle upgrade active and conserves money
    conn.execute("INSERT INTO weather_days(day, condition, temp_f, severity) VALUES (66, 'blizzard', 10, 2)")
    ow = outside_world.daily_outside_pulse(conn, day=66, tick=1584, seed="shuttle-test")
    assert ow["freight_status"] in ("delayed", "halted")
    assert _total_money(conn) == before_total
    conn.close()


def test_civic_resilience_api_and_cli(tmp_path, capsys):
    p = tmp_path / "cr_api.db"
    conn = dbmod.connect(p)
    _seed_resilience_town(conn, purse_cents=500000)
    civic_resilience.daily_resilience_tick(conn, day=20, tick=480)
    conn.commit()
    conn.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/civic/resilience?limit=5")
    assert resp.status_code == 200
    data = resp.json()
    assert data["upgrade_count"] == 1
    assert data["active_upgrades"][0]["upgrade_key"] == "municipal_battery_bank"

    rc = cli.main(["--db", str(p), "civic-resilience", "--limit", "5"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Civic Resilience: upgrades=1/4" in out
    assert "Municipal Battery Bank" in out

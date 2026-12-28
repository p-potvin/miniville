"""Cross-module tests for utilities modernization feedback & TV civic ticker (v3.11-v3.13)."""
from __future__ import annotations

from miniville import civic_resilience, db as dbmod, outside_world, tv, utilities


def _seed_grid_town(conn):
    for aid, name in ((1, "Alice"), (2, "Bob")):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (?, ?, 35, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, 80000)",
            (aid,),
        )
    conn.execute("INSERT OR REPLACE INTO town_account(id, balance_cents) VALUES (1, 500000)")
    conn.execute("INSERT INTO weather_days(day, condition, temp_f, severity) VALUES (30, 'clear', 70, 0)")


def _total_money(conn) -> int:
    wallets = conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS s FROM agent_state").fetchone()["s"]
    purse = conn.execute("SELECT COALESCE(balance_cents, 0) AS s FROM town_account WHERE id = 1").fetchone()["s"]
    return int(wallets) + int(purse)


def test_utilities_reflects_battery_bank_and_predictive_grid_ai(tmp_path):
    p_base = tmp_path / "u_base.db"
    c_base = dbmod.connect(p_base)
    _seed_grid_town(c_base)
    before_base = _total_money(c_base)
    base_res = utilities.daily_utilities(c_base, day=30, seed="u-seed")
    assert _total_money(c_base) == before_base
    c_base.close()

    p_up = tmp_path / "u_up.db"
    c_up = dbmod.connect(p_up)
    _seed_grid_town(c_up)
    civic_resilience.ensure_resilience_schema(c_up)
    c_up.execute(
        "INSERT INTO civic_modernization(upgrade_key, label, completed_day, cost_cents, stewards_paid, effect_summary) "
        "VALUES ('municipal_battery_bank', 'Municipal Battery Bank', 15, 60000, 2, 'buffers')"
    )
    c_up.execute(
        "INSERT INTO civic_modernization(upgrade_key, label, completed_day, cost_cents, stewards_paid, effect_summary) "
        "VALUES ('predictive_grid_ai', 'Predictive Grid AI', 25, 110000, 2, 'smooths')"
    )
    before_up = _total_money(c_up)
    up_res = utilities.daily_utilities(c_up, day=30, seed="u-seed")
    assert _total_money(c_up) == before_up

    assert up_res["supply_mw"] > base_res["supply_mw"]
    assert up_res["demand_mw"] <= base_res["demand_mw"]
    c_up.close()


def test_tv_broadcast_ticker_surfaces_civic_brief_headlines(tmp_path):
    p = tmp_path / "tv_civic.db"
    conn = dbmod.connect(p)
    _seed_grid_town(conn)
    civic_resilience.ensure_resilience_schema(conn)
    outside_world.ensure_outside_world_schema(conn)
    conn.execute(
        "INSERT INTO civic_modernization(upgrade_key, label, completed_day, cost_cents, stewards_paid, effect_summary) "
        "VALUES ('municipal_battery_bank', 'Municipal Battery Bank', 15, 60000, 2, 'buffers brownouts')"
    )
    conn.execute(
        "INSERT INTO outside_world_log(day, season, weather_condition, weather_severity, "
        "freight_status, supply_index, price_multiplier, visitors, migration_pressure, summary) "
        "VALUES (30, 'summer', 'clear', 0, 'arrived', 1.1, 0.94, 24, 0.2, 'convoy arrived')"
    )

    ticker = tv._broadcast_ticker(conn, tick=30 * 48)
    civic_items = [it for it in ticker if it.get("kind") == "civic_brief"]
    assert len(civic_items) >= 2
    assert any("Municipal Battery Bank" in it["text"] for it in civic_items)
    conn.close()

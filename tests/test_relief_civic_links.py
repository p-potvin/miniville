"""Cross-module tests for relief <-> trust_ledger <-> civic_reputation <-> outside_world (v3.15-v3.18)."""
from __future__ import annotations

from miniville import civic_reputation, db as dbmod, outside_world, relief


def _total_money(conn) -> int:
    wallets = conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS s FROM agent_state").fetchone()["s"]
    purse = conn.execute("SELECT COALESCE(balance_cents, 0) AS s FROM town_account WHERE id = 1").fetchone()["s"]
    return int(wallets) + int(purse)


def _seed_relief_town(conn):
    for aid, name, cash, standing in (
        (1, "Alice", 250000, 12),  # wealthy organizer / donor
        (2, "Bob", 10000, 2),      # recipient
        (3, "Cara", 12000, 3),     # recipient
    ):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (?, ?, 38, 'F', 1, 0, ?)",
            (aid, name, standing),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents, stress) VALUES (?, ?, 40.0)",
            (aid, cash),
        )
    conn.execute("INSERT OR REPLACE INTO town_account(id, balance_cents) VALUES (1, 300000)")
    conn.execute("INSERT INTO weather_days(day, condition, temp_f, severity) VALUES (14, 'clear', 60, 0)")


def test_supply_disruption_triggers_relief_updates_trust_and_civic_rep(tmp_path):
    p = tmp_path / "rel_ow.db"
    conn = dbmod.connect(p)
    _seed_relief_town(conn)
    outside_world.ensure_outside_world_schema(conn)
    conn.execute(
        "INSERT INTO outside_world_log(day, season, weather_condition, weather_severity, "
        "freight_status, supply_index, price_multiplier, visitors, migration_pressure, summary) "
        "VALUES (14, 'winter', 'blizzard', 2, 'halted', 0.72, 1.18, 2, -0.2, 'halted')"
    )

    before = _total_money(conn)
    drive = relief.daily_relief(conn, day=14, seed="rel-seed")
    assert drive is not None
    assert drive["trigger_kind"] == "supply_disruption"
    assert drive["raised_cents"] == drive["distributed_cents"]
    assert _total_money(conn) == before

    # Recipients gained trust toward organizer (id=1)
    row = conn.execute(
        "SELECT trust, reliability FROM trust_scores WHERE a_id = 2 AND b_id = 1"
    ).fetchone()
    assert row is not None
    assert float(row["trust"]) > 50.0
    assert float(row["reliability"]) > 50.0

    # Organizer earns civic_reputation credit
    rep = civic_reputation.civic_record(conn, 1, day=14)
    assert rep["reliefs_organized"] == 1
    assert rep["civic_bonus"] >= 0.45
    conn.close()

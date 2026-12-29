"""Cross-system invariant & event-schema tests (v3.03-v3.05)."""
from __future__ import annotations

from miniville import (
    civic_guarantees,
    civic_reputation,
    civic_resilience,
    crime,
    db as dbmod,
    events,
    outside_world,
    trust_ledger,
)


def _total_money(conn) -> int:
    wallets = conn.execute(
        "SELECT COALESCE(SUM(money_cents), 0) AS s FROM agent_state"
    ).fetchone()["s"]
    purse = conn.execute(
        "SELECT COALESCE(balance_cents, 0) AS s FROM town_account WHERE id = 1"
    ).fetchone()["s"]
    return int(wallets) + int(purse)


def _seed_mini_town(conn):
    conn.execute(
        "INSERT INTO places(id, name, kind, district) VALUES (1, 'Harbor Market', 'workplace', 'Lakeshore')"
    )
    for aid, name, cash in (
        (1, "Alice", 250000),
        (2, "Bob", 20000),
        (3, "Cara", 150000),
    ):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (?, ?, 35, 'F', 1, 0, 6)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents, stress) VALUES (?, ?, 35.0)",
            (aid, cash),
        )
    conn.execute(
        "INSERT INTO jobs(agent_id, place_id, role, wage_cents, shift_start, shift_end) "
        "VALUES (1, 1, 'steward', 15000, 16, 32)"
    )
    conn.execute(
        "INSERT INTO fire_brigade(agent_id, district, role, drills_completed, rescues_count, joined_tick) "
        "VALUES (1, 'Lakeshore', 'captain', 3, 0, 0)"
    )
    conn.execute("INSERT OR REPLACE INTO town_account(id, balance_cents) VALUES (1, 500000)")
    conn.execute("INSERT INTO weather_days(day, condition, temp_f, severity) VALUES (20, 'blizzard', 10, 2)")
    # Trust + distressed loan + feud
    trust_ledger.adjust_trust(conn, 1, 2, day=1, trust_delta=25.0, reliability_delta=15.0, reason="ally")
    trust_ledger.adjust_trust(conn, 2, 3, day=5, trust_delta=-10.0, grudge_delta=25.0, reason="feud")
    trust_ledger.adjust_trust(conn, 3, 2, day=5, trust_delta=-10.0, grudge_delta=22.0, reason="feud")
    trust_ledger.adjust_trust(conn, 2, 1, day=5, trust_delta=20.0, reason="ally")
    trust_ledger.adjust_trust(conn, 3, 1, day=5, trust_delta=22.0, reason="ally")
    conn.execute(
        "INSERT INTO loans(lender_id, borrower_id, principal_cents, remaining_cents, "
        "weekly_payment_cents, started_tick, missed_weeks, status) "
        "VALUES (3, 2, 50000, 40000, 10000, 0, 2, 'active')"
    )


def test_combined_civic_world_resilience_events_and_conservation(tmp_path):
    p = tmp_path / "inv.db"
    conn = dbmod.connect(p)
    _seed_mini_town(conn)
    before = _total_money(conn)

    outside_world.daily_outside_pulse(conn, day=20, tick=480, seed="inv-seed")
    civic_guarantees.daily_civic_guarantees(conn, day=20, tick=480, seed="inv-seed")
    civic_resilience.daily_resilience_tick(conn, day=20, tick=480, seed="inv-seed")
    rec = civic_reputation.civic_record(conn, 1, day=20)

    assert _total_money(conn) == before
    assert rec["civic_bonus"] > 0.0

    rows = conn.execute("SELECT * FROM events ORDER BY id ASC").fetchall()
    assert len(rows) >= 2
    for row in rows:
        assert isinstance(row["kind"], str) and row["kind"] == "town_event"
        assert isinstance(row["importance"], int)
        assert row["a_id"] is None or isinstance(row["a_id"], int)
        assert row["b_id"] is None or isinstance(row["b_id"], int)
        desc = events.describe(conn, row)
        assert isinstance(desc, str) and len(desc) > 5
    conn.close()


def test_crime_offend_prob_scales_with_outside_price_strain(tmp_path):
    p = tmp_path / "crime_ow.db"
    conn = dbmod.connect(p)
    assert crime.effective_offend_prob(conn) == crime.P_OFFEND

    outside_world.ensure_outside_world_schema(conn)
    conn.execute(
        "INSERT INTO outside_world_log(day, season, weather_condition, weather_severity, "
        "freight_status, supply_index, price_multiplier, visitors, migration_pressure, summary) "
        "VALUES (10, 'winter', 'blizzard', 2, 'halted', 0.70, 1.25, 2, -0.2, 'halted')"
    )
    strained = crime.effective_offend_prob(conn)
    assert strained > crime.P_OFFEND
    assert abs(strained - crime.P_OFFEND * 1.25) < 1e-9
    conn.close()

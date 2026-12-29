"""Cross-system tests for hardship -> civic_reputation, relief & household_solidarity (v3.51-v3.54)."""
from __future__ import annotations

from miniville import (
    civic_reputation,
    db as dbmod,
    hardship_events,
    household_solidarity,
    relief,
)


def test_hardship_feeds_civic_reputation_relief_wave_and_household_snapshot(tmp_path):
    p = tmp_path / "hardship_civic.db"
    conn = dbmod.connect(p)
    for aid, name, cents in (
        (1, "GenerousOne", 150000),
        (2, "NeighborB", 15000),
    ):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) "
            "VALUES (?, ?, 36, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, ?)",
            (aid, cents),
        )

    hardship_events.ensure_hardship_schema(conn)
    relief.ensure_relief_schema(conn)
    conn.execute(
        "INSERT INTO hardship_events(day, kind, a_id, b_id, amount_cents, trigger, summary) "
        "VALUES "
        "(10, 'price_squeeze', 2, 1, 0, 'brownout', 'prices jumped'), "
        "(11, 'feud_flareup', 1, 2, 0, 'halted_freight', 'argument flared'), "
        "(12, 'pantry_split', 1, 2, 2500, 'low_wallet', 'shared groceries')"
    )
    conn.commit()

    # 1. civic_reputation credits pantry_splits_given and marks town strained
    mood = civic_reputation.market_mood_context(conn)
    assert mood["hardship_strain_count"] == 2
    assert mood["strained"] is True

    rep_giver = civic_reputation.civic_record(conn, 1, day=12)
    assert rep_giver["pantry_splits_given"] == 1
    assert rep_giver["civic_bonus"] >= 0.35

    # 2. relief._detect_trigger fires hardship_wave on >= 2 recent hardship events
    trigger, district = relief._detect_trigger(conn, day=12, seed="seed-hw")
    assert trigger == "hardship_wave"
    assert district == "Townwide"

    # 3. household_wellbeing_snapshot surfaces hardship_resilience counts
    snap = household_solidarity.household_wellbeing_snapshot(conn, limit=5)
    hr = snap["hardship_resilience"]
    assert hr["price_squeezes"] == 1
    assert hr["feud_flareups"] == 1
    assert hr["pantry_splits"] == 1
    assert hr["total_shared_cents"] == 2500
    conn.close()

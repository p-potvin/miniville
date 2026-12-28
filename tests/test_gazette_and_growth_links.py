"""Cross-module integration tests for Gazette sections, gazette_brief & growth links (v3.07-v3.10)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import (
    civic_guarantees,
    civic_resilience,
    cli,
    db as dbmod,
    growth,
    newspaper,
    outside_world,
)
from miniville.ui.server import create_app


def test_newspaper_routes_new_civic_and_regional_tags():
    for tag in ("civic_guarantee", "peace_bond", "fragile_strain", "outside_world", "resilience", "modernization"):
        assert tag in newspaper.SECTIONS


def test_growth_effective_immigration_cap_responds_to_outside_world(tmp_path):
    p = tmp_path / "gw_mig.db"
    conn = dbmod.connect(p)
    assert growth.effective_immigration_cap(conn, 10) == 10

    outside_world.ensure_outside_world_schema(conn)
    conn.execute(
        "INSERT INTO outside_world_log(day, season, weather_condition, weather_severity, "
        "freight_status, supply_index, price_multiplier, visitors, migration_pressure, summary) "
        "VALUES (5, 'summer', 'clear', 0, 'arrived', 1.20, 0.90, 32, 0.60, 'boom')"
    )
    assert growth.effective_immigration_cap(conn, 10) > 10

    conn.execute(
        "INSERT INTO outside_world_log(day, season, weather_condition, weather_severity, "
        "freight_status, supply_index, price_multiplier, visitors, migration_pressure, summary) "
        "VALUES (6, 'winter', 'blizzard', 2, 'halted', 0.55, 1.27, 0, -0.90, 'freeze')"
    )
    assert growth.effective_immigration_cap(conn, 10) == 0
    conn.close()


def test_gazette_brief_api_and_cli(tmp_path, capsys):
    p = tmp_path / "gb_api.db"
    conn = dbmod.connect(p)
    for aid, name in ((1, "Alice"), (2, "Bob")):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (?, ?, 35, 'F', 1, 0, 8)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, 80000)",
            (aid,),
        )
    civic_guarantees.ensure_civic_guarantees_schema(conn)
    civic_resilience.ensure_resilience_schema(conn)
    outside_world.ensure_outside_world_schema(conn)
    conn.execute(
        "INSERT INTO civic_guarantees(day, kind, guarantor_id, beneficiary_id, amount_cents, summary) "
        "VALUES (10, 'loan_cosign', 1, 2, 10000, 'Alice backed Bob')"
    )
    conn.execute(
        "INSERT INTO outside_world_log(day, season, weather_condition, weather_severity, "
        "freight_status, supply_index, price_multiplier, visitors, migration_pressure, summary) "
        "VALUES (10, 'summer', 'clear', 0, 'arrived', 1.05, 0.97, 25, 0.2, 'convoy arrived')"
    )
    conn.execute(
        "INSERT INTO civic_modernization(upgrade_key, label, completed_day, cost_cents, stewards_paid, effect_summary) "
        "VALUES ('municipal_battery_bank', 'Municipal Battery Bank', 10, 60000, 2, 'buffers brownouts')"
    )
    conn.commit()
    conn.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/gazette/civic-brief?limit=5")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["headlines"]) >= 3
    assert data["guarantees"]["loans_rescued"] == 1
    assert data["resilience"]["upgrade_count"] == 1

    rc = cli.main(["--db", str(p), "gazette-brief", "--limit", "5"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Miniville Gazette" in out
    assert "Municipal Battery Bank" in out

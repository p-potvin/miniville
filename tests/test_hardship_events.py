"""Integration tests for the Compound Hardship & Town Friction Engine (v3.43-v3.46)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import (
    cli,
    db as dbmod,
    events,
    gazette_brief,
    hardship_events,
    newspaper,
    outside_world,
    trust_ledger,
    utilities,
)
from miniville.ui.server import create_app


def _seed_residents(conn):
    for aid, name, cents, stress, fun in (
        (1, "RichNeighbor", 150000, 10.0, 60.0),
        (2, "StrugglingBo", 12000, 40.0, 50.0),
        (3, "StrugglingJo", 18000, 35.0, 55.0),
        (4, "RivalAl", 60000, 25.0, 50.0),
        (5, "RivalBe", 62000, 25.0, 50.0),
    ):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) "
            "VALUES (?, ?, 34, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents, stress, fun) "
            "VALUES (?, ?, ?, ?)",
            (aid, cents, stress, fun),
        )


def test_hardship_events_conservation_gossip_flareup_and_cooldowns(tmp_path):
    p = tmp_path / "hardship.db"
    conn = dbmod.connect(p)
    _seed_residents(conn)
    outside_world.ensure_outside_world_schema(conn)
    utilities.ensure_utilities_schema(conn)
    trust_ledger.ensure_trust_schema(conn)

    # Trigger price squeeze + brownout + severe weather
    conn.execute(
        "INSERT INTO outside_world_log("
        "day, season, weather_condition, weather_severity, freight_status, "
        "freight_cargo, supply_index, price_multiplier, visitors, migration_pressure, summary"
        ") VALUES (10, 'winter', 'blizzard', 3, 'halted', 'produce', 0.65, 1.24, 1, -0.1, 'storm halted convoy')"
    )
    conn.execute(
        "INSERT INTO utility_days(day, demand_mw, supply_mw, renewable_pct, grid_status, outage_district) "
        "VALUES (10, 4.8, 3.2, 40.0, 'brownout', 'Lakeshore')"
    )
    # Seed wealthy neighbor trusting struggling resident, plus an existing rivalry
    trust_ledger.adjust_trust(conn, 1, 2, 9, trust_delta=20.0, reason="good_neighbor")
    trust_ledger.adjust_trust(conn, 4, 5, 9, trust_delta=-10.0, grudge_delta=14.0, reason="old_dispute")
    trust_ledger.adjust_trust(conn, 5, 4, 9, trust_delta=-8.0, grudge_delta=12.0, reason="old_dispute")
    conn.commit()

    total_before = conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]
    stats = hardship_events.daily_hardship_events(conn, day=10, tick=10 * 96, seed="seed-h")
    total_after = conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]

    # Strict money conservation
    assert total_after == total_before
    assert stats["price_squeeze"] == 1
    assert stats["feud_flareup"] == 1
    assert stats["pantry_split"] == 1
    assert stats["transferred_cents"] == hardship_events.PANTRY_TRANSFER_CENTS

    # Price squeeze raised stress, cut fun, and created negative gossip
    needy = conn.execute("SELECT stress, fun, money_cents FROM agent_state WHERE agent_id = 2").fetchone()
    # +6.0 squeeze stress - 5.0 pantry split stress relief = +1.0 net (40 -> 41)
    assert float(needy["stress"]) == 41.0
    assert float(needy["fun"]) == 46.0
    assert int(needy["money_cents"]) == 12000 + hardship_events.PANTRY_TRANSFER_CENTS

    gossip_row = conn.execute(
        "SELECT sentiment, summary FROM gossip_items WHERE day = 10 LIMIT 1"
    ).fetchone()
    assert gossip_row is not None
    assert gossip_row["sentiment"] == "negative"

    # Feud flared on both sides
    g_ab = conn.execute("SELECT grudge FROM trust_scores WHERE a_id = 4 AND b_id = 5").fetchone()["grudge"]
    g_ba = conn.execute("SELECT grudge FROM trust_scores WHERE a_id = 5 AND b_id = 4").fetchone()["grudge"]
    assert float(g_ab) >= 17.0
    assert float(g_ba) >= 15.0

    # Emitted events are valid and describable
    ev_rows = conn.execute("SELECT * FROM events WHERE kind = 'town_event'").fetchall()
    assert len(ev_rows) == 3
    for ev in ev_rows:
        desc = events.describe(conn, ev)
        assert isinstance(desc, str) and len(desc) > 0

    # 7-day cooldown prevents duplicate firing on Day 12
    stats_cd = hardship_events.daily_hardship_events(conn, day=12, tick=12 * 96, seed="seed-h")
    assert stats_cd["price_squeeze"] == 0
    assert stats_cd["feud_flareup"] == 0
    assert stats_cd["pantry_split"] == 0

    # Newspaper routing & gazette_brief integration
    assert newspaper.SECTIONS["hardship"] == "Town Life"
    assert newspaper.SECTIONS["hardship_flareup"] == "Neighbors"
    assert newspaper.SECTIONS["pantry_split"] == "Neighbors"

    brief = gazette_brief.build_civic_brief(conn, limit=5)
    assert brief["hardship_pulse"] is not None
    assert brief["hardship_pulse"]["total"] == 3
    assert brief["hardship_pulse"]["pantry_splits"] == 1
    assert any("Hardship Desk:" in h for h in brief["headlines"])
    conn.close()


def test_hardship_api_and_cli(tmp_path, capsys):
    p = tmp_path / "hardship_api.db"
    conn = dbmod.connect(p)
    _seed_residents(conn)
    trust_ledger.ensure_trust_schema(conn)
    trust_ledger.adjust_trust(conn, 1, 2, 4, trust_delta=18.0, reason="neighborly")
    conn.commit()
    hardship_events.daily_hardship_events(conn, day=5, tick=5 * 96, seed="seed-api")
    conn.commit()
    conn.close()

    app = create_app(p)
    client = TestClient(app)
    resp = client.get("/api/hardships/status?limit=5")
    assert resp.status_code == 200
    body = resp.json()
    assert body["pantry_splits"] == 1
    assert body["total_shared_cents"] == hardship_events.PANTRY_TRANSFER_CENTS

    rc = cli.main(["--db", str(p), "hardship-status", "--limit", "5"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Hardship Events:" in out
    assert "pantry_splits=1" in out

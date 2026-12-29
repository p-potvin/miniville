"""Cross-module integration tests for civic_reputation (v2.99-v3.02)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import (
    civic_guarantees,
    civic_reputation,
    cli,
    db as dbmod,
    outside_world,
    reconciliation,
    trust_ledger,
)
from miniville.ui.server import create_app


def _seed(conn):
    for aid, name, standing in (
        (1, "Alice", 8),
        (2, "Bob", 8),
        (3, "Cara", 5),
    ):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (?, ?, 36, 'F', 1, 0, ?)",
            (aid, name, standing),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, 80000)",
            (aid,),
        )
    conn.execute(
        "INSERT INTO fire_brigade(agent_id, district, role, drills_completed, rescues_count, joined_tick) "
        "VALUES (1, 'Downtown', 'captain', 4, 2, 0)"
    )


def test_civic_reputation_aggregates_all_systems_and_trust_tilt(tmp_path):
    p = tmp_path / "crep.db"
    conn = dbmod.connect(p)
    _seed(conn)
    civic_guarantees.ensure_civic_guarantees_schema(conn)
    reconciliation.ensure_reconciliation_schema(conn)
    outside_world.ensure_outside_world_schema(conn)

    conn.execute(
        "INSERT INTO civic_guarantees(day, kind, guarantor_id, beneficiary_id, amount_cents, summary) "
        "VALUES (10, 'loan_cosign', 1, 2, 10000, 'backed loan')"
    )
    conn.execute(
        "INSERT INTO civic_guarantees(day, kind, guarantor_id, beneficiary_id, amount_cents, summary) "
        "VALUES (11, 'peace_bond', 1, 3, 5000, 'posted peace bond')"
    )
    conn.execute(
        "INSERT INTO reconciliation_truces(day, mediator_id, a_id, b_id, grudge_drop, summary) "
        "VALUES (12, 1, 2, 3, 12.0, 'brokered truce')"
    )
    conn.execute(
        "INSERT INTO outside_world_log(day, season, weather_condition, weather_severity, "
        "freight_status, supply_index, price_multiplier, visitors, migration_pressure, summary) "
        "VALUES (12, 'winter', 'blizzard', 2, 'halted', 0.82, 1.11, 2, -0.1, 'halted')"
    )

    alice = civic_reputation.civic_record(conn, 1, day=12)
    bob = civic_reputation.civic_record(conn, 2, day=12)
    assert alice["loans_backed"] == 1
    assert alice["peace_bonds"] == 1
    assert alice["truces_brokered"] == 1
    assert alice["brigade_rescues"] == 2
    assert alice["civic_bonus"] > bob["civic_bonus"]

    mood = civic_reputation.market_mood_context(conn)
    assert mood["strained"] is True
    assert mood["freight_status"] == "halted"

    trust_ledger.adjust_trust(conn, 3, 1, day=12, trust_delta=20.0, reason="ally")
    trust_ledger.adjust_trust(conn, 3, 2, day=12, trust_delta=-10.0, grudge_delta=20.0, reason="feud")
    assert civic_reputation.voter_trust_tilt(conn, 3, 1) > 0.0
    assert civic_reputation.voter_trust_tilt(conn, 3, 2) < 0.0
    conn.close()


def test_civic_reputation_api_and_cli(tmp_path, capsys):
    p = tmp_path / "crep_api.db"
    conn = dbmod.connect(p)
    _seed(conn)
    conn.commit()
    conn.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/civic/reputation?limit=5")
    assert resp.status_code == 200
    data = resp.json()
    assert data["candidates"][0]["name"] == "Alice"
    assert data["candidates"][0]["brigade_rescues"] == 2

    rc = cli.main(["--db", str(p), "civic-reputation", "--limit", "5"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Civic Reputation" in out
    assert "Alice" in out

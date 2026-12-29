"""Cross-module tests for broker trust credit, household wellbeing snapshot & Gazette pulse (v3.35-v3.38)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import clique_mediation, db as dbmod, gazette_brief, outside_world, trust_ledger
from miniville.ui.server import create_app


def test_clique_mediation_credits_broker_in_trust_ledger(tmp_path):
    p = tmp_path / "brk.db"
    conn = dbmod.connect(p)
    for aid, name in ((1, "Alice"), (2, "Bob"), (3, "BrokerMia")):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (?, ?, 34, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute("INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, 50000)", (aid,))

    # Build minimal social_cliques & clique_members schema via module query expectation
    conn.execute("INSERT INTO social_cliques(id, day, name, size) VALUES (1, 10, 'North', 1), (2, 10, 'South', 1)")
    conn.execute("INSERT INTO clique_members(clique_id, agent_id) VALUES (1, 1), (2, 2)")

    # Cross-clique grudge between Alice & Bob; BrokerMia connected to both
    trust_ledger.adjust_trust(conn, 1, 2, day=5, trust_delta=-10.0, grudge_delta=12.0, reason="spat")
    trust_ledger.adjust_trust(conn, 3, 1, day=5, trust_delta=20.0, reason="friend")
    trust_ledger.adjust_trust(conn, 3, 2, day=5, trust_delta=20.0, reason="friend")
    trust_ledger.adjust_trust(conn, 1, 3, day=5, trust_delta=15.0, reason="friend")
    trust_ledger.adjust_trust(conn, 2, 3, day=5, trust_delta=15.0, reason="friend")

    res = clique_mediation.daily_broker_mediation(conn, day=10)
    assert res["mediated"] is True
    assert res["broker_id"] == 3

    for party in (1, 2):
        row = conn.execute(
            "SELECT trust, reliability FROM trust_scores WHERE a_id = ? AND b_id = 3",
            (party,),
        ).fetchone()
        assert row is not None
        assert float(row["trust"]) > 65.0
        assert float(row["reliability"]) > 50.0
    conn.close()


def test_household_solidarity_brief_api_and_gazette_top_household(tmp_path):
    p = tmp_path / "hh_brief.db"
    conn = dbmod.connect(p)
    conn.execute("INSERT INTO households(id, name) VALUES (1, 'Maple House')")
    for aid, name in ((1, "Alice"), (2, "Bob")):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, household_id, standing) "
            "VALUES (?, ?, 36, 'F', 1, 0, 1, 6)",
            (aid, name),
        )
        conn.execute("INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, 80000)", (aid,))
    conn.execute(
        "INSERT INTO relationships(a_id, b_id, familiarity, affinity, romance, label) "
        "VALUES (1, 2, 40, 82.0, 0, 'spouse')"
    )
    outside_world.ensure_outside_world_schema(conn)
    conn.execute(
        "INSERT INTO outside_world_log(day, season, weather_condition, weather_severity, "
        "freight_status, supply_index, price_multiplier, visitors, migration_pressure, summary) "
        "VALUES (10, 'spring', 'clear', 0, 'arrived', 1.05, 0.97, 20, 0.1, 'ok')"
    )
    conn.commit()

    brief = gazette_brief.build_civic_brief(conn, limit=5)
    assert brief["top_household"] is not None
    assert brief["top_household"]["household_name"] == "Maple House"
    conn.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/households/solidarity-brief?limit=5")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 1
    assert data["households"][0]["household_name"] == "Maple House"
    assert data["freight_status"] == "arrived"

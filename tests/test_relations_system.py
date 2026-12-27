"""End-to-end integration test for low-RAM relational systems (v1.03-v1.06)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import (
    coalitions,
    db as dbmod,
    gossip,
    social_graph,
    trust_ledger,
    world,
)
from miniville.ui.server import create_app


def test_relations_pipeline_and_api(tmp_path):
    db_path = tmp_path / "rel.db"
    conn = dbmod.connect(db_path)
    world.create_world(conn)
    conn.execute("UPDATE town_account SET balance_cents = 1000000 WHERE id = 1")
    home = conn.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]

    ids = []
    for i in range(1, 5):
        conn.execute(
            """INSERT INTO agents (uuid, name, sex, age, marital_status, occupation,
               hobbies_json, home_place_id, alive, is_child)
               VALUES (?, ?, 'Female', ?, 'never_married', 'artisan', '["reading"]', ?, 1, 0)""",
            (f"r{i}", f"Citizen {i}", 25 + i * 3, home),
        )
        aid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        ids.append(aid)
        conn.execute(
            "INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress, hunger) VALUES (?, ?, 10000, 50, 50, 20, 20)",
            (aid, home),
        )
    a, b, c, d = ids

    # B is close friends with A and C -> triadic closure introduces A & C
    for x, y in ((a, b), (b, c), (a, d), (c, d)):
        conn.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 75, 65, 'friend')",
            (min(x, y), max(x, y)),
        )
    trust_ledger.adjust_trust(conn, a, b, day=1, trust_delta=15, grudge_delta=5, reason="favor")
    dbmod.set_meta(conn, "seed", "rel-seed")
    dbmod.set_meta(conn, "tick", str(10 * 48))
    conn.commit()

    before_money = (
        conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"]
        + conn.execute("SELECT balance_cents FROM town_account WHERE id = 1").fetchone()["balance_cents"]
    )

    intro = social_graph.daily_introductions(conn, day=10, seed="rel-seed")
    sync = trust_ledger.daily_trust_sync(conn, day=10, seed="rel-seed")
    coal = coalitions.recompute_coalitions(conn, day=10, seed="rel-seed", force=True)
    conn.commit()

    after_money = (
        conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"]
        + conn.execute("SELECT balance_cents FROM town_account WHERE id = 1").fetchone()["balance_cents"]
    )
    assert after_money == before_money
    assert intro["held"] is True
    assert sync["intro_updates"] >= 2
    assert coal["updated"] is True and coal["cliques"] == 1
    conn.close()

    client = TestClient(create_app(db_path))
    for path in ("/api/social-graph", "/api/trust", "/api/coalitions", "/api/gossip", "/api/reconciliation", "/api/household-alliances", "/api/mutual-aid", "/api/relations/storylines", "/api/clique-rivalries", "/api/relations/agent/1", "/api/relations/health", "/api/relations/history", "/api/relations/export", "/api/relations/pillars", "/api/clique-gatherings", "/api/household-gifts", "/api/household-solidarity", "/api/relations/digest", "/api/relations/asymmetries", "/api/relations/audit", "/api/relations/bench", "/api/gossip/pulse", "/api/relations/brokers", "/api/coalitions/morale", "/api/relations/milestones", "/api/household-alliances/active", "/api/relations/trends", "/api/relations/doctor", "/api/relations/feed", "/api/relations/stats", "/api/relations/overview"):
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} returned {resp.status_code}"

    ov = client.get("/api/relations/overview").json()
    assert ov["social_graph"]["total_introductions"] >= 1
    assert ov["trust"]["total_pairs"] >= 1
    assert ov["coalitions"]["total_cliques"] == 1
    assert "gossip" in ov
    assert "reconciliation" in ov
    assert "household_alliances" in ov
    assert "mutual_aid" in ov
    assert "storylines" in ov
    assert "clique_rivalries" in ov
    assert "health" in ov

    tv_payload = client.get("/api/tv").json()
    for key in ("social_graph", "trust", "coalitions", "gossip", "reconciliation", "household_alliances", "mutual_aid", "relation_storylines", "clique_rivalries", "relation_health", "top_pillar", "household_gifts", "household_solidarity", "trust_asymmetry"):
        assert key in tv_payload, f"missing TV key {key}"

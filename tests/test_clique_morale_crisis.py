"""Tests for brownout and severe-weather crisis_drag in clique_morale."""
from miniville import clique_morale, coalitions, trust_ledger, utilities
from miniville import db as dbmod


def test_clique_morale_drops_during_brownout_and_storm(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        coalitions.ensure_coalitions_schema(conn)
        trust_ledger.ensure_trust_schema(conn)
        utilities.ensure_utilities_schema(conn)
        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, standing) VALUES ('A', 30, 1, 0, 50)"
        )
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO agent_state (agent_id, social, stress, money_cents) VALUES (?, 60.0, 20.0, 5000)",
            (aid,),
        )
        conn.execute("INSERT INTO social_cliques (day, name, size) VALUES (1, 'Pier Crew', 1)")
        cid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cid, aid))

        calm = clique_morale.clique_morale_snapshot(conn, limit=5)[0]
        assert calm["crisis_drag"] == 0.0

        conn.execute("INSERT INTO utility_days (day, grid_status) VALUES (2, 'brownout')")
        conn.execute(
            "INSERT INTO weather_days (day, condition, temp_f, severity) VALUES (2, 'storm', 30, 2)"
        )
        crisis = clique_morale.clique_morale_snapshot(conn, limit=5)[0]
        assert crisis["crisis_drag"] == 8.0
        assert abs(calm["morale_score"] - crisis["morale_score"] - 8.0) < 1e-6
    finally:
        conn.close()

"""Tests for boycott filtering and crisis deferral in clique_events."""
from miniville import clique_events, coalitions, trust_ledger, utilities
from miniville import db as dbmod


def test_clique_gathering_defers_in_brownout_and_skips_boycotted_venue(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        coalitions.ensure_coalitions_schema(conn)
        trust_ledger.ensure_trust_schema(conn)
        utilities.ensure_utilities_schema(conn)

        conn.execute(
            "INSERT INTO places (name, kind, district, capacity, tags) VALUES ('Boycotted Cafe', 'food', 'Center', 20, '[]')"
        )
        bad_v = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO places (name, kind, district, capacity, tags) VALUES ('Safe Park', 'park', 'Center', 30, '[]')"
        )
        good_v = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO groups (name, kind, venue_id) VALUES ('Club', 'club', ?)", (good_v,))
        gid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO boycotts (group_id, place_id, started_day, until_day, reason) VALUES (?, ?, 1, 20, 'grudge')",
            (gid, bad_v),
        )

        ids = []
        for i in range(3):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 30, 1, 0, 50)",
                (f"M{i}",),
            )
            aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                "INSERT INTO agent_state (agent_id, social, fun, money_cents) VALUES (?, 40.0, 40.0, 5000)",
                (aid,),
            )
            ids.append(aid)

        conn.execute("INSERT INTO social_cliques (day, name, size) VALUES (2, 'Harbor Circle', 3)")
        cid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        for aid in ids:
            conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cid, aid))

        # Brownout defers gathering
        conn.execute("INSERT INTO utility_days (day, grid_status) VALUES (3, 'brownout')")
        deferred = clique_events.daily_clique_gathering(conn, day=3, seed="s1")
        assert deferred == {"held": False, "reason": "brownout_deferred", "attendees": 0}

        # Clear grid picks Safe Park, skipping Boycotted Cafe
        conn.execute("INSERT INTO utility_days (day, grid_status) VALUES (4, 'normal')")
        res = clique_events.daily_clique_gathering(conn, day=4, seed="s1")
        assert res["held"] is True
        row = conn.execute("SELECT place_id FROM clique_gatherings WHERE day = 4").fetchone()
        assert row["place_id"] == good_v
    finally:
        conn.close()

"""Tests for positive gossip_items logged on clique gatherings."""
from miniville import clique_events, coalitions, gossip, trust_ledger
from miniville import db as dbmod


def test_clique_gathering_logs_positive_gossip(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        coalitions.ensure_coalitions_schema(conn)
        trust_ledger.ensure_trust_schema(conn)
        gossip.ensure_gossip_schema(conn)
        conn.execute(
            "INSERT INTO places (name, kind, district, capacity, tags) VALUES ('Town Park', 'park', 'Center', 30, '[]')"
        )
        ids = []
        for i in range(3):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 30, 1, 0, 50)",
                (f"G{i}",),
            )
            aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                "INSERT INTO agent_state (agent_id, social, fun, money_cents) VALUES (?, 40.0, 40.0, 5000)",
                (aid,),
            )
            ids.append(aid)

        conn.execute("INSERT INTO social_cliques (day, name, size) VALUES (1, 'Oak Circle', 3)")
        cid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        for aid in ids:
            conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cid, aid))

        res = clique_events.daily_clique_gathering(conn, day=2, seed="g1")
        assert res["held"] is True
        g = conn.execute("SELECT clique_id, sentiment, reach_count FROM gossip_items").fetchall()
        assert len(g) == 1
        assert g[0]["clique_id"] == cid
        assert g[0]["sentiment"] == "positive"
        assert g[0]["reach_count"] == 3
    finally:
        conn.close()

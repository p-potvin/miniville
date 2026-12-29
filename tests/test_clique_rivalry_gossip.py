"""Tests for negative gossip_items logged when inter-clique rivalries are recorded."""
from miniville import clique_rivalry, coalitions, gossip, trust_ledger
from miniville import db as dbmod


def test_clique_rivalry_logs_negative_gossip_for_circle(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        coalitions.ensure_coalitions_schema(conn)
        trust_ledger.ensure_trust_schema(conn)
        gossip.ensure_gossip_schema(conn)
        ids = []
        for name in ("A1", "B1"):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 30, 1, 0, 50)",
                (name,),
            )
            ids.append(conn.execute("SELECT last_insert_rowid()").fetchone()[0])

        conn.execute("INSERT INTO social_cliques (day, name, size) VALUES (3, 'East', 1)")
        ca = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO social_cliques (day, name, size) VALUES (3, 'West', 1)")
        cb = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (ca, ids[0]))
        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cb, ids[1]))
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 25.0, 50.0, 12.0)",
            (ids[0], ids[1]),
        )

        res = clique_rivalry.recompute_clique_rivalries(conn, day=4, force=True)
        assert res["rivalries"] == 1
        g = conn.execute("SELECT clique_id, sentiment, reach_count FROM gossip_items").fetchall()
        assert len(g) == 1
        assert g[0]["clique_id"] == ca
        assert g[0]["sentiment"] == "negative"
        assert g[0]["reach_count"] == 1
    finally:
        conn.close()

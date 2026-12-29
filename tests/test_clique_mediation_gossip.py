"""Tests for positive gossip reputation credit when brokers mediate cliques."""
from miniville import clique_mediation, gossip, trust_ledger
from miniville import db as dbmod


def test_broker_mediation_records_positive_gossip_for_broker(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
        gossip.ensure_gossip_schema(conn)
        conn.execute(
            """CREATE TABLE IF NOT EXISTS social_cliques (
                 id INTEGER PRIMARY KEY AUTOINCREMENT,
                 day INTEGER,
                 name TEXT,
                 size INTEGER
               )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS clique_members (
                 clique_id INTEGER,
                 agent_id INTEGER,
                 PRIMARY KEY (clique_id, agent_id)
               )"""
        )
        ids = []
        for name in ("Broker", "Alice", "Bob"):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 30, 1, 0, 50)",
                (name,),
            )
            ids.append(conn.execute("SELECT last_insert_rowid()").fetchone()[0])

        conn.execute("INSERT INTO social_cliques (day, name, size) VALUES (5, 'East', 2)")
        c1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO social_cliques (day, name, size) VALUES (5, 'West', 2)")
        c2 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c1, ids[0]))
        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c2, ids[0]))
        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c1, ids[1]))
        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c2, ids[2]))

        # Broker has high mutual trust so social_brokers picks them
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 80.0, 75.0, 0.0)",
            (ids[0], ids[1]),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 80.0, 75.0, 0.0)",
            (ids[0], ids[2]),
        )
        # Cross-clique grudge between Alice and Bob
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 35.0, 50.0, 10.0)",
            (ids[1], ids[2]),
        )

        res = clique_mediation.daily_broker_mediation(conn, day=6)
        assert res["mediated"] is True
        g = conn.execute(
            "SELECT subject_id, sentiment, summary FROM gossip_items WHERE subject_id = ?",
            (ids[0],),
        ).fetchall()
        assert len(g) == 1
        assert g[0]["sentiment"] == "positive"
        assert "cooled cross-clique tension" in g[0]["summary"]
    finally:
        conn.close()

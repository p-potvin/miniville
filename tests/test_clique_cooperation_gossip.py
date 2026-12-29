"""Tests for positive gossip_items logged on inter-clique cooperation."""
from miniville import clique_cooperation, gossip, trust_ledger
from miniville import db as dbmod


def test_clique_cooperation_logs_positive_gossip(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
        gossip.ensure_gossip_schema(conn)
        conn.execute(
            """CREATE TABLE IF NOT EXISTS social_cliques (
                 id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER, name TEXT, size INTEGER
               )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS clique_members (
                 clique_id INTEGER, agent_id INTEGER, PRIMARY KEY (clique_id, agent_id)
               )"""
        )
        ids = []
        for i in range(4):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 30, 1, 0, 50)",
                (f"M{i}",),
            )
            ids.append(conn.execute("SELECT last_insert_rowid()").fetchone()[0])

        conn.execute("INSERT INTO social_cliques (day, name, size) VALUES (4, 'North', 2)")
        ca = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO social_cliques (day, name, size) VALUES (4, 'South', 2)")
        cb = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (ca, ids[0]))
        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (ca, ids[1]))
        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cb, ids[2]))
        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cb, ids[3]))

        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 72.0, 70.0, 0.0)",
            (ids[0], ids[2]),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 68.0, 70.0, 0.0)",
            (ids[1], ids[3]),
        )

        res = clique_cooperation.maybe_clique_cooperation(conn, day=5)
        assert res["cooperated"] is True
        g = conn.execute("SELECT sentiment, clique_id, summary FROM gossip_items").fetchall()
        assert len(g) == 1
        assert g[0]["sentiment"] == "positive"
        assert g[0]["clique_id"] == ca
    finally:
        conn.close()

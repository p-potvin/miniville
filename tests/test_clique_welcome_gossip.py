"""Tests for positive gossip_items logged on bridge-sponsored clique induction."""
from miniville import clique_welcome, gossip, trust_ledger
from miniville import db as dbmod


def test_clique_induction_logs_positive_gossip(tmp_path):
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
        for name in ("Newcomer", "Sponsor A", "Sponsor B"):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 30, 1, 0, 50)",
                (name,),
            )
            ids.append(conn.execute("SELECT last_insert_rowid()").fetchone()[0])

        conn.execute("INSERT INTO social_cliques (day, name, size) VALUES (3, 'Mill Circle', 2)")
        cid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cid, ids[1]))
        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cid, ids[2]))

        for sp in (ids[1], ids[2]):
            conn.execute(
                "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 70.0, 65.0, 0.0)",
                (ids[0], sp),
            )

        res = clique_welcome.daily_clique_inductions(conn, day=4)
        assert res["inducted"] == 1
        g = conn.execute("SELECT clique_id, sentiment, reach_count FROM gossip_items").fetchall()
        assert len(g) == 1
        assert g[0]["clique_id"] == cid
        assert g[0]["sentiment"] == "positive"
        assert g[0]["reach_count"] == 2
    finally:
        conn.close()

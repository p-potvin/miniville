"""Tests for same_clique detection in trust_coalitions.shared_rival_coalitions."""
from miniville import coalitions, trust_coalitions, trust_ledger
from miniville import db as dbmod


def test_shared_rival_coalitions_flags_same_clique_pileon(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        coalitions.ensure_coalitions_schema(conn)
        trust_ledger.ensure_trust_schema(conn)
        ids = []
        for name in ("Ally1", "Ally2", "Outsider"):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 30, 1, 0, 50)",
                (name,),
            )
            ids.append(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
        a1, a2, out = ids

        conn.execute("INSERT INTO social_cliques (day, name, size) VALUES (2, 'Inner Ring', 2)")
        cid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cid, a1))
        conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cid, a2))

        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 20.0, 40.0, 15.0)",
            (a1, out),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 20.0, 40.0, 18.0)",
            (a2, out),
        )

        res = trust_coalitions.shared_rival_coalitions(conn, limit=5)
        assert len(res) == 1
        assert res[0]["target_id"] == out
        assert res[0]["same_clique"] is True
    finally:
        conn.close()

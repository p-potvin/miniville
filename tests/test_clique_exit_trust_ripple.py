"""Tests for bounded trust_ledger ripple when a member exits a clique."""
from miniville import clique_defection, trust_ledger
from miniville import db as dbmod


def test_clique_exit_chills_trust_with_bounded_peers(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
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
        for i in range(4):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 30, 1, 0, 50)",
                (f"Peer {i}",),
            )
            ids.append(conn.execute("SELECT last_insert_rowid()").fetchone()[0])

        conn.execute("INSERT INTO social_cliques (day, name, size) VALUES (5, 'Harbor Crew', 4)")
        cid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        for aid in ids:
            conn.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cid, aid))

        # Member 0 holds strong grudges (>= 15) against members 1 and 2
        for target in (ids[1], ids[2]):
            conn.execute(
                "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) "
                "VALUES (?, ?, 30.0, 50.0, 20.0)",
                (ids[0], target),
            )
        # Seed baseline peer -> leaver trust
        for peer in ids[1:]:
            conn.execute(
                "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) "
                "VALUES (?, ?, 60.0, 60.0, 0.0)",
                (peer, ids[0]),
            )

        res = clique_defection.daily_clique_exits(conn, day=6)
        assert res["exits"] == 1
        # Remaining peers saw bounded trust drop (-1.5)
        for peer in ids[1:]:
            row = conn.execute(
                "SELECT trust, reliability FROM trust_scores WHERE a_id = ? AND b_id = ?",
                (peer, ids[0]),
            ).fetchone()
            assert abs(float(row["trust"]) - 58.5) < 1e-6
            assert abs(float(row["reliability"]) - 59.0) < 1e-6
    finally:
        conn.close()

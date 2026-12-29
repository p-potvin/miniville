"""Tests for trust reward and positive gossip when an ally pushes back a rumor."""
from miniville import db as dbmod
from miniville import gossip, gossip_retraction, trust_ledger


def test_rumor_pushback_rewards_defender_with_trust_and_positive_gossip(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
        gossip.ensure_gossip_schema(conn)
        ids = []
        for name in ("Rumor Monger", "Target", "Loyal Ally"):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 30, 1, 0, 50)",
                (name,),
            )
            ids.append(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
        src, sub, ally = ids

        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 75.0, 70.0, 0.0)",
            (ally, sub),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 60.0, 60.0, 0.0)",
            (sub, ally),
        )
        conn.execute(
            "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) "
            "VALUES (4, ?, ?, 'negative', 2, -2.0, 'Nasty rumor')",
            (src, sub),
        )

        res = gossip_retraction.daily_rumor_pushback(conn, day=5)
        assert res["pushbacks"] == 1

        ts = conn.execute(
            "SELECT trust, reliability FROM trust_scores WHERE a_id = ? AND b_id = ?",
            (sub, ally),
        ).fetchone()
        assert abs(float(ts["trust"]) - 62.0) < 1e-6
        assert abs(float(ts["reliability"]) - 61.5) < 1e-6

        g = conn.execute(
            "SELECT subject_id, sentiment FROM gossip_items WHERE subject_id = ? AND sentiment = 'positive'",
            (ally,),
        ).fetchall()
        assert len(g) == 1
    finally:
        conn.close()

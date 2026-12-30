"""Tests for net_sentiment and tone in gossip_pulse.gossip_reputation_pulse."""
from miniville import db as dbmod
from miniville import gossip, gossip_pulse


def test_gossip_pulse_computes_net_sentiment_and_tone(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        gossip.ensure_gossip_schema(conn)
        conn.execute("INSERT INTO agents (name, age, alive, is_child, standing) VALUES ('Hero', 30, 1, 0, 60)")
        hero = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO agents (name, age, alive, is_child, standing) VALUES ('Villain', 30, 1, 0, 30)")
        vil = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        conn.execute(
            "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) "
            "VALUES (5, ?, ?, 'positive', 4, 1.0, 'Good deed')",
            (vil, hero),
        )
        for _ in range(2):
            conn.execute(
                "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) "
                "VALUES (5, ?, ?, 'negative', 3, -1.0, 'Scandal')",
                (hero, vil),
            )

        rows = gossip_pulse.gossip_reputation_pulse(conn, limit=5)
        by_id = {r["agent_id"]: r for r in rows}
        assert by_id[hero]["net_sentiment"] == 1
        assert by_id[hero]["tone"] == "praised"
        assert by_id[vil]["net_sentiment"] == -2
        assert by_id[vil]["tone"] == "embattled"
    finally:
        conn.close()

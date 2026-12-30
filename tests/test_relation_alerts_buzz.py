"""Tests for embattled top_gossip_buzz alert in relation_alerts.relation_storylines."""
from miniville import db as dbmod
from miniville import gossip, relation_alerts


def test_relation_storylines_flags_embattled_gossip_buzz(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        gossip.ensure_gossip_schema(conn)
        conn.execute("INSERT INTO agents (name, age, alive, is_child, standing) VALUES ('Marcus', 40, 1, 0, 35)")
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) "
            "VALUES (5, ?, ?, 'negative', 4, -2.0, 'Rumor')",
            (aid, aid),
        )
        s = relation_alerts.relation_storylines(conn)
        assert s["top_gossip_buzz"] is not None
        assert s["top_gossip_buzz"]["name"] == "Marcus"
        assert s["top_gossip_buzz"]["tone"] == "embattled"
        assert any("Buzz: Marcus is embattled" in h for h in s["headlines"])
    finally:
        conn.close()

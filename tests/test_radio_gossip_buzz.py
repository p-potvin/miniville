"""Tests for Gossip Buzz line on WMNV 94.3 FM radio bulletin."""
from miniville import db as dbmod
from miniville import gossip, radio


def test_radio_bulletin_reports_top_gossip_buzz(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        gossip.ensure_gossip_schema(conn)
        conn.execute("INSERT INTO agents (name, age, alive, is_child, standing) VALUES ('Mayor Bea', 50, 1, 0, 70)")
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) "
            "VALUES (5, ?, ?, 'negative', 6, -2.0, 'Controversy')",
            (aid, aid),
        )
        res = radio.build_radio_civic_bulletin(conn)
        buzz = [b for b in res["bulletins"] if b.startswith("Gossip Buzz:")]
        assert len(buzz) == 1
        assert "Mayor Bea" in buzz[0]
        assert "embattled" in buzz[0]
    finally:
        conn.close()

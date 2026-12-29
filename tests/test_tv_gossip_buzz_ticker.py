"""Tests for GOSSIP BUZZ alert on the TV broadcast ticker."""
from miniville import db as dbmod
from miniville import gossip, tv


def test_tv_ticker_broadcasts_top_gossip_buzz(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        gossip.ensure_gossip_schema(conn)
        conn.execute("INSERT INTO agents (name, age, alive, is_child, standing) VALUES ('Elena', 34, 1, 0, 65)")
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) "
            "VALUES (6, ?, ?, 'positive', 5, 1.5, 'Saved a neighbor')",
            (aid, aid),
        )
        items = tv._broadcast_ticker(conn, tick=6 * 48)
        alerts = [it for it in items if it.get("kind") == "gossip_buzz"]
        assert len(alerts) == 1
        assert alerts[0]["badge"] == "💬 GOSSIP BUZZ"
        assert "Elena" in alerts[0]["text"]
        assert "praised" in alerts[0]["text"]
        assert alerts[0]["agent_id"] == aid
    finally:
        conn.close()

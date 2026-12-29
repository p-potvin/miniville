"""Tests for active_boycotts and gossip_items_7d in relation_health."""
from miniville import db as dbmod
from miniville import gossip, relation_health


def test_relation_health_reports_boycotts_and_recent_gossip(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        gossip.ensure_gossip_schema(conn)
        conn.execute(
            "INSERT INTO places (name, kind, district, capacity, tags) VALUES ('Shop', 'shop', 'Center', 10, '[]')"
        )
        pid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO groups (name, kind, venue_id) VALUES ('Club', 'club', ?)", (pid,))
        gid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO boycotts (group_id, place_id, started_day, until_day, reason) VALUES (?, ?, 1, 20, 'grudge')",
            (gid, pid),
        )
        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, standing) VALUES ('A', 30, 1, 0, 50)"
        )
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) "
            "VALUES (10, ?, ?, 'negative', 2, -1.0, 'Fresh rumor')",
            (aid, aid),
        )
        conn.execute(
            "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) "
            "VALUES (1, ?, ?, 'negative', 2, -1.0, 'Old rumor')",
            (aid, aid),
        )

        m = relation_health.social_health_metrics(conn)
        assert m["active_boycotts"] == 1
        assert m["gossip_items_7d"] == 1
    finally:
        conn.close()

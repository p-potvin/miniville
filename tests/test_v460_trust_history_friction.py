"""Tests for v4.60 active_boycotts and gossip_items_7d tracking in trust_history."""
from __future__ import annotations

from miniville import db as dbmod, gossip, trust_history


def test_trust_history_records_boycotts_and_gossip_7d(tmp_path):
    p = tmp_path / "th_v460.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    a = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 31, 'M', 1, 0)")
    b = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO places (name, kind, district) VALUES ('Corner Shop', 'workplace', 'Center')")
    place_id = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO groups (name, kind, venue_id) VALUES ('Mill Union', 'union', ?)", (place_id,))
    group_id = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    gossip.ensure_gossip_schema(c)
    c.execute(
        """INSERT INTO gossip_items
           (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
           VALUES (1, ?, ?, 'negative', 1, -1.0, 'Old rumor')""",
        (a, b),
    )
    c.execute(
        """INSERT INTO gossip_items
           (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
           VALUES (5, ?, ?, 'positive', 1, 1.0, 'Fresh praise')""",
        (a, b),
    )
    c.execute(
        """INSERT INTO gossip_items
           (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
           VALUES (10, ?, ?, 'positive', 2, 1.5, 'Today buzz')""",
        (b, a),
    )
    c.execute(
        "INSERT INTO boycotts (group_id, place_id, started_day, until_day, reason) VALUES (?, ?, 8, 15, 'prices')",
        (group_id, place_id),
    )
    c.commit()

    res = trust_history.record_daily_snapshot(c, day=10)
    c.commit()
    assert res["active_boycotts"] == 1
    assert res["gossip_items_7d"] == 2  # days 5 and 10 (day 1 is outside [4, 10])

    summ = trust_history.history_summary(c, limit=10)
    assert summ["series"][0]["active_boycotts"] == 1
    assert summ["series"][0]["gossip_items_7d"] == 2
    c.close()


def test_trust_history_migrates_legacy_table(tmp_path):
    p = tmp_path / "th_legacy.db"
    c = dbmod.connect(p)
    c.execute("DROP TABLE IF EXISTS social_health_log")
    c.execute(
        """CREATE TABLE social_health_log (
               day INTEGER PRIMARY KEY,
               avg_trust REAL NOT NULL,
               avg_reliability REAL NOT NULL,
               grudge_ratio REAL NOT NULL,
               polarization_index REAL NOT NULL,
               clique_count INTEGER NOT NULL,
               clique_coverage REAL NOT NULL,
               cohesion_score REAL NOT NULL
           )"""
    )
    c.execute(
        "INSERT INTO social_health_log VALUES (1, 50.0, 50.0, 0.0, 0.0, 0, 0.0, 50.0)"
    )
    c.commit()

    summ = trust_history.history_summary(c, limit=10)
    assert summ["days_recorded"] == 1
    assert summ["series"][0]["active_boycotts"] == 0
    assert summ["series"][0]["gossip_items_7d"] == 0
    c.close()

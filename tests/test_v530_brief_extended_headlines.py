"""Tests for extended relations_brief_headlines (v5.30)."""
from miniville import db, trust_brief, trust_history


def test_relations_brief_headlines_includes_trend_leaderboard_and_gossip(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 85.0, 80.0, 0.0, 2, "favor"), (1, 3, 28.0, 32.0, 12.0, 2, "conflict")],
    )
    trust_history.ensure_trust_history_schema(c)
    c.executemany(
        """INSERT INTO social_health_log(
               day, avg_trust, avg_reliability, grudge_ratio, polarization_index,
               clique_count, clique_coverage, cohesion_score, active_boycotts, gossip_items_7d
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (1, 50.0, 50.0, 0.0, 0.0, 1, 0.5, 50.0, 0, 1),
            (2, 55.0, 52.0, 0.1, 2.0, 1, 0.5, 53.0, 0, 2),
        ],
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS gossip_items (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               day INTEGER NOT NULL,
               source_id INTEGER NOT NULL,
               subject_id INTEGER NOT NULL,
               clique_id INTEGER,
               sentiment TEXT NOT NULL,
               reach_count INTEGER NOT NULL DEFAULT 1,
               summary TEXT NOT NULL DEFAULT ''
           )"""
    )
    c.execute(
        "INSERT INTO gossip_items(day, source_id, subject_id, sentiment, reach_count, summary) "
        "VALUES (2, 1, 3, 'negative', 4, 'Broke a promise')"
    )
    c.commit()

    hl = trust_brief.relations_brief_headlines(c, limit=5)
    assert any(h.startswith("Trust trend:") for h in hl)
    assert any(h.startswith("Trust leaderboard:") for h in hl)
    assert any(h.startswith("Gossip buzz: Carol is embattled") for h in hl)

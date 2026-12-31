"""Tests for trust_history.history_headline (v5.28)."""
from miniville import db, trust_history


def test_history_headline_none_with_single_day(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    trust_history.ensure_trust_history_schema(c)
    trust_history.record_daily_snapshot(c, day=1)
    c.commit()
    assert trust_history.history_headline(c) is None


def test_history_headline_reports_delta_and_counts(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    trust_history.ensure_trust_history_schema(c)
    c.executemany(
        """INSERT INTO social_health_log(
               day, avg_trust, avg_reliability, grudge_ratio, polarization_index,
               clique_count, clique_coverage, cohesion_score, active_boycotts, gossip_items_7d
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (1, 50.0, 50.0, 0.0, 0.0, 1, 0.5, 50.0, 0, 1),
            (2, 56.0, 54.0, 0.1, 2.0, 1, 0.5, 54.5, 1, 3),
        ],
    )
    c.commit()
    hl = trust_history.history_headline(c)
    assert hl is not None
    assert "+4.5 cohesion over 2d" in hl
    assert "3 gossip 7d" in hl
    assert "1 boycott(s)" in hl

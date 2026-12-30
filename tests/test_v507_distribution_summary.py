"""Tests for distribution_summary (v5.07)."""
from miniville import db, trust_distribution


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol"), (4, "Dan")],
    )
    c.commit()
    return c


def test_distribution_summary_empty(tmp_path):
    c = _conn(tmp_path)
    s = trust_distribution.distribution_summary(c)
    assert s["total_pairs"] == 0
    assert s["dominant_bucket"] == "neutral"
    assert s["positive_share"] == 0.0
    assert s["negative_share"] == 0.0
    assert s["skew"] == 0.0


def test_distribution_summary_positive_skew(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (1, 2, 72.0, 70.0, 0.0, 1, "favor"),
            (2, 1, 85.0, 80.0, 0.0, 1, "bond"),
            (3, 4, 65.0, 62.0, 0.0, 2, "chat"),
            (4, 3, 20.0, 30.0, 12.0, 2, "conflict"),
        ],
    )
    c.commit()
    s = trust_distribution.distribution_summary(c)
    assert s["total_pairs"] == 4
    assert s["grudge_pairs"] == 1
    assert s["dominant_bucket"] == "trusted"
    assert s["positive_share"] == 0.75
    assert s["negative_share"] == 0.25
    assert s["skew"] == 0.5

"""Tests for trust_leaderboard.leaderboard_headline (v5.27)."""
from miniville import db, trust_leaderboard


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.commit()
    return c


def test_leaderboard_headline_none_when_empty(tmp_path):
    c = _conn(tmp_path)
    assert trust_leaderboard.leaderboard_headline(c) is None


def test_leaderboard_headline_compares_top_and_bottom(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 85.0, 80.0, 0.0, 2, "favor"), (1, 3, 30.0, 35.0, 12.0, 2, "conflict")],
    )
    c.commit()
    hl = trust_leaderboard.leaderboard_headline(c)
    assert hl is not None
    assert "Bob leads (85)" in hl
    assert "Carol (30, gap 55)" in hl

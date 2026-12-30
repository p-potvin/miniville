"""Tests for recent_changes_headline (v5.20)."""
from miniville import db, trust_recent


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.commit()
    return c


def test_recent_changes_headline_none_when_empty(tmp_path):
    c = _conn(tmp_path)
    assert trust_recent.recent_changes_headline(c) is None


def test_recent_changes_headline_summarizes_day_and_grudges(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 65.0, 62.0, 0.0, 6, "favor"), (2, 1, 35.0, 40.0, 9.0, 7, "conflict")],
    )
    c.commit()
    hl = trust_recent.recent_changes_headline(c)
    assert hl is not None
    assert "2 edge(s)" in hl
    assert "day 7" in hl
    assert "1 with active grudges" in hl

"""Tests for reliability_headline (v5.18)."""
from miniville import db, trust_reliability


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.commit()
    return c


def test_reliability_headline_none_when_narrow(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 60.0, 62.0, 0.0, 1, "favor"), (1, 3, 55.0, 55.0, 0.0, 1, "chat")],
    )
    c.commit()
    assert trust_reliability.reliability_headline(c) is None


def test_reliability_headline_reports_wide_spread(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 75.0, 82.0, 0.0, 2, "favor"), (1, 3, 40.0, 38.0, 8.0, 2, "default")],
    )
    c.commit()
    hl = trust_reliability.reliability_headline(c)
    assert hl is not None
    assert "Bob" in hl
    assert "Carol" in hl
    assert "spread 44" in hl

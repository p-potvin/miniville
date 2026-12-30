"""Tests for polarity_headline (v5.08)."""
from miniville import db, trust_polarity


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.commit()
    return c


def test_polarity_headline_none_when_calm(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 3, 55.0, 55.0, 0.0, 1, "chat"), (2, 3, 62.0, 60.0, 0.0, 1, "chat")],
    )
    c.commit()
    assert trust_polarity.polarity_headline(c) is None


def test_polarity_headline_reports_high_spread(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 3, 82.0, 75.0, 0.0, 2, "favor"), (2, 3, 30.0, 35.0, 10.0, 2, "conflict")],
    )
    c.commit()
    hl = trust_polarity.polarity_headline(c)
    assert hl is not None
    assert "Carol" in hl
    assert "spread 52" in hl

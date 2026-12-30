"""Tests for coalition_headline (v5.15)."""
from miniville import db, trust_coalitions


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.commit()
    return c


def test_coalition_headline_none_when_empty(tmp_path):
    c = _conn(tmp_path)
    assert trust_coalitions.coalition_headline(c) is None


def test_coalition_headline_reports_shared_rival(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 3, 30.0, 40.0, 12.0, 2, "conflict"), (2, 3, 35.0, 42.0, 15.0, 2, "snub")],
    )
    c.commit()
    hl = trust_coalitions.coalition_headline(c)
    assert hl is not None
    assert "Alice and Bob" in hl
    assert "Carol" in hl
    assert "27" in hl

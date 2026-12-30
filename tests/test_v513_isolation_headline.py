"""Tests for isolation_headline (v5.13)."""
from miniville import db, trust_isolated


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.commit()
    return c


def test_isolation_headline_none_when_everyone_has_ally(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 70.0, 65.0, 0.0, 1, "favor"), (2, 1, 68.0, 65.0, 0.0, 1, "favor")],
    )
    c.commit()
    assert trust_isolated.isolation_headline(c) is None


def test_isolation_headline_reports_zero_ally_and_rivals(tmp_path):
    c = _conn(tmp_path)
    c.execute(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (1, 2, 30.0, 35.0, 12.0, 2, "conflict"),
    )
    c.commit()
    hl = trust_isolated.isolation_headline(c)
    assert hl is not None
    assert "Bob" in hl
    assert "1 rival(s)" in hl

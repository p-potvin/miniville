"""Tests for dormant_headline (v5.19)."""
from miniville import db, trust_dormant


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.commit()
    return c


def test_dormant_headline_none_when_fresh(tmp_path):
    c = _conn(tmp_path)
    c.execute(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (1, 2, 60.0, 60.0, 0.0, 10, 'chat')"
    )
    c.commit()
    assert trust_dormant.dormant_headline(c, current_day=12, min_age_days=14) is None


def test_dormant_headline_reports_oldest_and_grudges(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 40.0, 45.0, 5.0, 2, "conflict"), (2, 1, 55.0, 55.0, 0.0, 20, "chat")],
    )
    c.commit()
    hl = trust_dormant.dormant_headline(c, current_day=25, min_age_days=14)
    assert hl is not None
    assert "Alice -> Bob" in hl
    assert "23d idle" in hl
    assert "carrying grudges" in hl

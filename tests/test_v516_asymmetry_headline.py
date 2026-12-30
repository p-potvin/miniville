"""Tests for asymmetry_headline (v5.16)."""
from miniville import db, trust_asymmetry


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.commit()
    return c


def test_asymmetry_headline_none_when_mild(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 65.0, 60.0, 0.0, 1, "chat"), (2, 1, 45.0, 50.0, 0.0, 1, "chat")],
    )
    c.commit()
    assert trust_asymmetry.asymmetry_headline(c) is None


def test_asymmetry_headline_reports_severe_gap(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 82.0, 75.0, 0.0, 2, "favor"), (2, 1, 40.0, 45.0, 6.0, 2, "snub")],
    )
    c.commit()
    hl = trust_asymmetry.asymmetry_headline(c)
    assert hl is not None
    assert "Alice vs Bob" in hl
    assert "gap 42" in hl
    assert "Alice trusts more" in hl

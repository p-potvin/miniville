"""Tests for betrayal_headline (v5.09)."""
from miniville import db, trust_reciprocity


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.commit()
    return c


def test_betrayal_headline_none_when_balanced(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 60.0, 60.0, 0.0, 1, "chat"), (2, 1, 58.0, 58.0, 0.0, 1, "chat")],
    )
    c.commit()
    assert trust_reciprocity.betrayal_headline(c) is None


def test_betrayal_headline_flags_secret_grudge(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 75.0, 65.0, 0.0, 2, "favor"), (2, 1, 45.0, 45.0, 9.0, 2, "snub")],
    )
    c.commit()
    hl = trust_reciprocity.betrayal_headline(c)
    assert hl is not None
    assert "Alice -> Bob" in hl
    assert "secret grudge 9" in hl

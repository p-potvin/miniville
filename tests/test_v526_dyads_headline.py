"""Tests for trust_dyads.dyads_headline (v5.26)."""
from miniville import db, trust_dyads


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.commit()
    return c


def test_dyads_headline_none_when_empty(tmp_path):
    c = _conn(tmp_path)
    assert trust_dyads.dyads_headline(c) is None


def test_dyads_headline_prefers_rivalry(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 30.0, 35.0, 12.0, 2, "conflict"), (2, 1, 34.0, 40.0, 8.0, 2, "conflict")],
    )
    c.commit()
    hl = trust_dyads.dyads_headline(c)
    assert hl is not None
    assert "Hottest mutual rivalry: Alice vs Bob" in hl
    assert "avg grudge 10.0" in hl


def test_dyads_headline_falls_back_to_bond(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 78.0, 74.0, 0.0, 2, "favor"), (2, 1, 82.0, 76.0, 0.0, 2, "favor")],
    )
    c.commit()
    hl = trust_dyads.dyads_headline(c)
    assert hl is not None
    assert "Top mutual bond: Alice & Bob" in hl

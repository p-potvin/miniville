"""Tests for bonds_headline (v5.17)."""
from miniville import db, trust_bonds


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.commit()
    return c


def test_bonds_headline_none_when_empty(tmp_path):
    c = _conn(tmp_path)
    assert trust_bonds.bonds_headline(c) is None


def test_bonds_headline_reports_strongest_pair(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 80.0, 76.0, 0.0, 2, "favor"), (2, 1, 84.0, 80.0, 0.0, 2, "favor")],
    )
    c.commit()
    hl = trust_bonds.bonds_headline(c)
    assert hl is not None
    assert "Alice & Bob" in hl
    assert "avg trust 82" in hl

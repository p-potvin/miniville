"""Tests for household_solidarity.solidarity_headline (v5.24)."""
from miniville import db, household_solidarity


def test_solidarity_headline_none_when_empty(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    assert household_solidarity.solidarity_headline(c) is None


def test_solidarity_headline_reports_warmest_and_strained(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO households(id, name) VALUES (?, ?)",
        [(1, "Oak House"), (2, "Pine House")],
    )
    c.executemany(
        "INSERT INTO agents(id, name, household_id, alive) VALUES (?, ?, ?, 1)",
        [(1, "Alice", 1), (2, "Bob", 1), (3, "Carol", 2), (4, "Dan", 2)],
    )
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (1, 2, 85.0, 80.0, 0.0, 2, "favor"),
            (2, 1, 82.0, 78.0, 0.0, 2, "favor"),
            (3, 4, 30.0, 35.0, 12.0, 2, "conflict"),
            (4, 3, 28.0, 32.0, 10.0, 2, "conflict"),
        ],
    )
    c.commit()
    hl = household_solidarity.solidarity_headline(c)
    assert hl is not None
    assert "Oak House warmest" in hl
    assert "Pine House most strained" in hl

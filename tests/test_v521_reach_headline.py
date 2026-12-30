"""Tests for reach_headline (v5.21)."""
from miniville import db, trust_reach


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol"), (4, "Dan")],
    )
    c.commit()
    return c


def test_reach_headline_none_when_no_allies(tmp_path):
    c = _conn(tmp_path)
    c.execute(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (1, 2, 40.0, 45.0, 5.0, 1, 'snub')"
    )
    c.commit()
    assert trust_reach.reach_headline(c) is None


def test_reach_headline_spotlights_top_connector(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (1, 2, 75.0, 70.0, 0.0, 2, "favor"),
            (1, 3, 68.0, 65.0, 0.0, 2, "chat"),
            (1, 4, 30.0, 35.0, 12.0, 2, "conflict"),
        ],
    )
    c.commit()
    hl = trust_reach.reach_headline(c)
    assert hl is not None
    assert "Alice" in hl
    assert "2 trusted ally/allies" in hl
    assert "1 rival(s)" in hl

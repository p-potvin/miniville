"""Tests for pair_summary (v5.03)."""
from miniville import db, trust_pair


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.commit()
    return c


def test_pair_summary_neutral_default(tmp_path):
    c = _conn(tmp_path)
    s = trust_pair.pair_summary(c, 1, 2)
    assert s["status"] == "neutral"
    assert s["has_secret_grudge"] is False
    assert s["a_name"] == "Alice"
    assert s["b_name"] == "Bob"


def test_pair_summary_mutual_bond(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 72.0, 70.0, 0.0, 3, "favor"), (2, 1, 68.0, 65.0, 0.0, 3, "favor")],
    )
    c.commit()
    s = trust_pair.pair_summary(c, 1, 2)
    assert s["status"] == "mutual_bond"
    assert s["has_secret_grudge"] is False


def test_pair_summary_mutual_feud(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 30.0, 40.0, 8.0, 4, "conflict"), (2, 1, 35.0, 42.0, 6.0, 4, "conflict")],
    )
    c.commit()
    s = trust_pair.pair_summary(c, 1, 2)
    assert s["status"] == "mutual_feud"
    assert s["has_secret_grudge"] is False


def test_pair_summary_lopsided_and_secret_grudge(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 70.0, 60.0, 0.0, 5, "chat"), (2, 1, 45.0, 45.0, 7.0, 5, "snub")],
    )
    c.commit()
    s = trust_pair.pair_summary(c, 1, 2)
    assert s["status"] == "lopsided"
    assert s["has_secret_grudge"] is True

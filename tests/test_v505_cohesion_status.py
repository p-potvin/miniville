"""Tests for cohesion_status (v5.05)."""
from miniville import db, trust_cohesion


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.commit()
    return c


def test_cohesion_status_steady_default(tmp_path):
    c = _conn(tmp_path)
    s = trust_cohesion.cohesion_status(c)
    assert s["climate"] == "steady"
    assert s["cohesion_score"] == 50.0
    assert "steady" in s["headline"]


def test_cohesion_status_cohesive(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 80.0, 78.0, 0.0, 2, "favor"), (2, 1, 75.0, 72.0, 0.0, 2, "favor")],
    )
    c.commit()
    s = trust_cohesion.cohesion_status(c)
    assert s["climate"] == "cohesive"
    assert s["cohesion_score"] >= 65.0
    assert "cohesive" in s["headline"]


def test_cohesion_status_strained_by_grudge_share(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (1, 2, 70.0, 70.0, 0.0, 2, "favor"),
            (2, 1, 70.0, 70.0, 0.0, 2, "favor"),
            (1, 3, 60.0, 60.0, 12.0, 3, "conflict"),
        ],
    )
    c.commit()
    s = trust_cohesion.cohesion_status(c)
    assert s["climate"] == "strained"
    assert s["grudge_share"] >= 0.25
    assert "strained" in s["headline"]

"""Tests for mediator_summary (v5.12)."""
from miniville import db, trust_mediators


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.commit()
    return c


def test_mediator_summary_none_when_no_bridge(tmp_path):
    c = _conn(tmp_path)
    s = trust_mediators.mediator_summary(c, 1, 2)
    assert s["has_mediator"] is False
    assert s["count"] == 0
    assert s["best_mediator"] is None
    assert s["mediators"] == []


def test_mediator_summary_picks_best_bridge(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 3, 75.0, 70.0, 0.0, 2, "favor"), (2, 3, 80.0, 75.0, 0.0, 2, "favor")],
    )
    c.commit()
    s = trust_mediators.mediator_summary(c, 1, 2)
    assert s["has_mediator"] is True
    assert s["count"] == 1
    assert s["best_mediator"]["name"] == "Carol"
    assert s["best_mediator"]["bridge_score"] == 77.5

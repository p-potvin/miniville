"""Tests for reasons_summary (v5.04)."""
from miniville import db, trust_reasons


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.commit()
    return c


def test_reasons_summary_empty(tmp_path):
    c = _conn(tmp_path)
    s = trust_reasons.reasons_summary(c)
    assert s["total_reasons"] == 0
    assert s["total_pairs"] == 0
    assert s["top_reason"] is None
    assert s["top_grudge_reason"] is None
    assert s["reasons"] == []


def test_reasons_summary_ranks_top_and_grudge(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (1, 2, 68.0, 65.0, 0.0, 2, "favor"),
            (2, 1, 70.0, 66.0, 0.0, 2, "favor"),
            (1, 3, 62.0, 60.0, 0.0, 3, "favor"),
            (3, 1, 32.0, 40.0, 12.0, 4, "default"),
        ],
    )
    c.commit()
    s = trust_reasons.reasons_summary(c, limit=10)
    assert s["total_reasons"] == 2
    assert s["total_pairs"] == 4
    assert s["top_reason"]["reason"] == "favor"
    assert s["top_reason"]["pair_count"] == 3
    assert s["top_grudge_reason"]["reason"] == "default"
    assert s["top_grudge_reason"]["avg_grudge"] == 12.0

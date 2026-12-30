"""Tests for hotspots_summary (v5.11)."""
from miniville import db, trust_hotspots


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.commit()
    return c


def test_hotspots_summary_empty(tmp_path):
    c = _conn(tmp_path)
    s = trust_hotspots.hotspots_summary(c)
    assert s["total"] == 0
    assert s["mutual_feud_count"] == 0
    assert s["hottest_pair"] is None
    assert s["hotspots"] == []


def test_hotspots_summary_counts_mutual_feuds(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (1, 2, 25.0, 35.0, 14.0, 3, "conflict"),
            (2, 1, 28.0, 38.0, 12.0, 3, "conflict"),
            (3, 1, 40.0, 45.0, 11.0, 4, "snub"),
        ],
    )
    c.commit()
    s = trust_hotspots.hotspots_summary(c)
    assert s["total"] == 3
    assert s["mutual_feud_count"] == 2
    assert s["hottest_pair"]["a_id"] == 1
    assert s["hottest_pair"]["b_id"] == 2
    assert s["hottest_pair"]["mutual_feud"] is True

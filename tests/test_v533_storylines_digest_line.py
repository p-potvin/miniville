"""Tests for relation_alerts.storylines_digest_line (v5.33)."""
from miniville import db, relation_alerts


def test_storylines_digest_line_none_when_empty(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    assert relation_alerts.storylines_digest_line(c) is None


def test_storylines_digest_line_prioritizes_hotspot(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 25.0, 35.0, 14.0, 3, "conflict"), (2, 1, 28.0, 38.0, 12.0, 3, "conflict")],
    )
    c.commit()
    line = relation_alerts.storylines_digest_line(c)
    assert line is not None
    assert line.startswith("Hotspot:")
    assert "Alice vs Bob" in line

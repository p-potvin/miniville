"""Tests for relation_health.health_headline (v5.32)."""
from miniville import db, relation_health


def test_health_headline_formats_metrics(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive, is_child) VALUES (?, ?, 1, 0)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.execute(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (1, 2, 60.0, 60.0, 0.0, 1, 'favor')"
    )
    c.commit()
    hl = relation_health.health_headline(c)
    assert hl.startswith("Town health:")
    assert "cohesion" in hl
    assert "avg trust 60.0" in hl

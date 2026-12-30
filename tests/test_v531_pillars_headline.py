"""Tests for social_influence.social_pillars_headline (v5.31)."""
from miniville import db, social_influence


def test_social_pillars_headline_none_when_empty(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    assert social_influence.social_pillars_headline(c) is None


def test_social_pillars_headline_spotlights_leader(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive, is_child, standing) VALUES (?, ?, 1, 0, 50.0)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(2, 1, 75.0, 70.0, 0.0, 2, "favor"), (3, 1, 72.0, 68.0, 0.0, 2, "favor")],
    )
    c.commit()
    hl = social_influence.social_pillars_headline(c)
    assert hl is not None
    assert "Village pillar: Alice" in hl
    assert "2 trusted" in hl

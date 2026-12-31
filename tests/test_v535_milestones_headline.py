"""Tests for trust_milestones.milestones_headline (v5.35)."""
from miniville import db, trust_milestones


def test_milestones_headline_none_when_empty(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    assert trust_milestones.milestones_headline(c) is None


def test_milestones_headline_reports_latest(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    trust_milestones.ensure_bond_milestones_schema(c)
    c.execute(
        "INSERT INTO bond_milestones(a_id, b_id, day, avg_trust, summary) "
        "VALUES (1, 2, 12, 86.5, 'Deep bond')"
    )
    c.commit()
    hl = trust_milestones.milestones_headline(c)
    assert hl is not None
    assert "Alice & Bob" in hl
    assert "86.5" in hl
    assert "day 12" in hl

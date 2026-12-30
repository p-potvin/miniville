"""Tests for clique_morale.morale_headline (v5.23)."""
from miniville import clique_morale, db


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.execute(
        "INSERT INTO social_cliques(id, day, name, size, avg_affinity, avg_trust) "
        "VALUES (1, 1, 'Harbor Crew', 2, 50.0, 50.0)"
    )
    c.executemany(
        "INSERT INTO clique_members(clique_id, agent_id) VALUES (1, ?)",
        [(1,), (2,)],
    )
    c.commit()
    return c


def test_morale_headline_none_without_cliques(tmp_path):
    c = db.connect(tmp_path / "empty.db")
    db.init_db(c)
    assert clique_morale.morale_headline(c) is None


def test_morale_headline_reports_strained_circle(tmp_path):
    c = _conn(tmp_path)
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 25.0, 30.0, 15.0, 1, "conflict"), (2, 1, 30.0, 35.0, 12.0, 1, "conflict")],
    )
    c.commit()
    hl = clique_morale.morale_headline(c)
    assert hl is not None
    assert "strained" in hl
    assert "Harbor Crew" in hl

"""Tests for clique_rivalry.rivalry_headline (v5.41)."""
from miniville import clique_rivalry, db


def test_rivalry_headline_none_when_empty(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    clique_rivalry.ensure_clique_rivalry_schema(c)
    assert clique_rivalry.rivalry_headline(c) is None


def test_rivalry_headline_reports_escalated_pair(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO social_cliques(id, day, name, size, avg_affinity, avg_trust) "
        "VALUES (?, 1, ?, 2, 50.0, 50.0)",
        [(1, "Harbor Crew"), (2, "Mill Circle")],
    )
    clique_rivalry.ensure_clique_rivalry_schema(c)
    c.execute(
        "INSERT INTO clique_rivalries(day, clique_a_id, clique_b_id, grudge_edges, avg_grudge, summary) "
        "VALUES (3, 1, 2, 4, 18.5, 'Tension')"
    )
    c.commit()
    hl = clique_rivalry.rivalry_headline(c)
    assert hl is not None
    assert "escalated" in hl
    assert "Harbor Crew vs Mill Circle" in hl
    assert "4 grudge link(s)" in hl
